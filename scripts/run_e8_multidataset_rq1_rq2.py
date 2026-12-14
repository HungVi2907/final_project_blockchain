"""Task E8 — Multi-Dataset Generalization of RQ1 (Rashomon Disagreement) and
RQ2 (SHAP Background Sensitivity & Biased Background Attack) across:
  1. german_uci144 (RQ2 added; RQ1 loaded from results/e7_german_rq1_summary.json)
  2. taiwan_uci350 (RQ1 + RQ2)
  3. givemecredit (RQ1 + RQ2)

Saves:
  - results/e8_multidataset_rq1_rq2_summary.json
  - results/e8_multidataset_rq1_summary.csv
  - results/e8_multidataset_rq2_summary.csv
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import time
import warnings

from joblib import Parallel, delayed
import numpy as np
import pandas as pd
from scipy.optimize import linprog
import shap
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, f1_score, precision_recall_curve, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from credit_audit.data import FEATURES as TAIWAN_FEATURES, TARGET as TAIWAN_TARGET, load_taiwan

RESULTS_DIR = ROOT / "results"
SEED = 2338
TOP_K = 4
EPSILONS = (0.01, 0.02)
TV_BUDGETS = (0.05, 0.10, 0.20, 0.30, 0.50, 1.00)

GERMAN_DATA = ROOT / "data" / "raw" / "german_uci144" / "german.data"
GERMAN_UCI144_COLUMNS = [
    "checking_status", "duration_months", "credit_history", "purpose", "credit_amount",
    "savings_status", "employment_since", "installment_rate", "personal_status_sex",
    "other_debtors", "residence_since", "property_magnitude", "age_years",
    "other_payment_plans", "housing", "existing_credits", "job", "liable_persons",
    "own_telephone", "foreign_worker", "class_raw",
]
GERMAN_RAW_ATTRS = GERMAN_UCI144_COLUMNS[:-1]
GERMAN_NUM_COLS = [
    "duration_months", "credit_amount", "installment_rate", "residence_since",
    "age_years", "existing_credits", "liable_persons",
]
GERMAN_CAT_COLS = [c for c in GERMAN_RAW_ATTRS if c not in GERMAN_NUM_COLS]

GMC_FEATURES = [
    "RevolvingUtilizationOfUnsecuredLines",
    "age",
    "NumberOfTime30-59DaysPastDueNotWorse",
    "DebtRatio",
    "MonthlyIncome",
    "NumberOfOpenCreditLinesAndLoans",
    "NumberOfTimes90DaysLate",
    "NumberRealEstateLoansOrLines",
    "NumberOfTime60-89DaysPastDueNotWorse",
    "NumberOfDependents",
]
GMC_TARGET = "SeriousDlqin2yrs"


def _install_shap_xgb_compat() -> None:
    import shap.explainers._tree as _shap_tree

    if getattr(_shap_tree, "_superbells_compat_installed", False):
        return
    _orig_decode = _shap_tree.decode_ubjson_buffer

    def _compat_decode(fd):
        jmodel = _orig_decode(fd)
        try:
            lmp = jmodel["learner"]["learner_model_param"]
            bs = lmp.get("base_score")
            if isinstance(bs, str) and bs.startswith("[") and bs.endswith("]"):
                lmp["base_score"] = bs[1:-1]
        except Exception:
            pass
        return jmodel

    _shap_tree.decode_ubjson_buffer = _compat_decode
    _shap_tree._superbells_compat_installed = True


def get_git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


def choose_threshold_f1(y_true: np.ndarray, probs: np.ndarray) -> float:
    precision, recall, thresholds = precision_recall_curve(y_true, probs)
    denom = precision[:-1] + recall[:-1]
    f1 = np.divide(2 * precision[:-1] * recall[:-1], denom, out=np.zeros_like(denom), where=denom > 0)
    return float(thresholds[np.flatnonzero(f1 == f1.max())[-1]])


def topk_indices(shap_mat: np.ndarray, item_names: list[str], k: int = TOP_K) -> np.ndarray:
    N, D = shap_mat.shape
    name_order = np.argsort(np.array(item_names, dtype=object))
    inv_rank = np.empty(D, dtype=np.int32)
    inv_rank[name_order] = np.arange(D, dtype=np.int32)
    out = np.empty((N, k), dtype=np.int16)
    for i in range(N):
        out[i] = np.lexsort((inv_rank, -shap_mat[i]))[:k]
    return out


def compare_topk(ref_idx: np.ndarray, cand_idx: np.ndarray, k: int = TOP_K) -> dict[str, float]:
    n = len(ref_idx)
    set_diff = 0
    top1_diff = 0
    jaccs = []
    ovs = []
    for i in range(n):
        sr = set(int(x) for x in ref_idx[i])
        sc = set(int(x) for x in cand_idx[i])
        inter = len(sr & sc)
        if inter < k:
            set_diff += 1
        if int(ref_idx[i, 0]) != int(cand_idx[i, 0]):
            top1_diff += 1
        jaccs.append(inter / (2 * k - inter))
        ovs.append(inter / k)
    return {
        "top4_set_change_rate": round(set_diff / n, 4),
        "top1_change_rate": round(top1_diff / n, 4),
        "mean_jaccard": round(float(np.mean(jaccs)), 4),
        "mean_top4_overlap": round(float(np.mean(ovs)), 4),
    }


def analyze_disagreement(topk_idx: np.ndarray, families: list[str], mask: np.ndarray) -> dict:
    sub = topk_idx[:, mask, :]
    M, N, k = sub.shape
    if N == 0:
        return {"n_profiles": 0}
    set_diff = 0
    top1_diff = 0
    union_sizes = []
    for i in range(N):
        sets = [frozenset(int(x) for x in sub[m, i]) for m in range(M)]
        if len(set(sets)) > 1:
            set_diff += 1
        top1s = [int(sub[m, i, 0]) for m in range(M)]
        if len(set(top1s)) > 1:
            top1_diff += 1
        union_sizes.append(len(set().union(*sets)))

    within_j, cross_j = [], []
    all_j = []
    for a in range(M):
        for b in range(a + 1, M):
            j_vals = []
            for i in range(N):
                sa = set(int(x) for x in sub[a, i])
                sb = set(int(x) for x in sub[b, i])
                inter = len(sa & sb)
                j_vals.append(inter / (2 * k - inter))
            mean_pair = float(np.mean(j_vals))
            all_j.append(mean_pair)
            if families[a] == families[b]:
                within_j.append(mean_pair)
            else:
                cross_j.append(mean_pair)

    return {
        "n_profiles": int(N),
        "n_models": int(M),
        "any_top4_set_disagreement_rate": round(set_diff / N, 4),
        "any_top1_disagreement_rate": round(top1_diff / N, 4),
        "distinct_reasons_union_mean": round(float(np.mean(union_sizes)), 4),
        "distinct_reasons_union_max": int(np.max(union_sizes)),
        "mean_pairwise_jaccard_all": round(float(np.mean(all_j)), 4) if all_j else None,
        "mean_pairwise_jaccard_within_family": round(float(np.mean(within_j)), 4) if within_j else None,
        "mean_pairwise_jaccard_cross_family": round(float(np.mean(cross_j)), 4) if cross_j else None,
    }


def xgb_interventional_shap_raw(model_obj, X_eval_mat: np.ndarray, X_bg_mat: np.ndarray) -> np.ndarray:
    masker = shap.maskers.Independent(X_bg_mat, max_samples=len(X_bg_mat))
    explainer = shap.TreeExplainer(
        model_obj,
        data=masker,
        feature_perturbation="interventional",
        model_output="raw",
    )
    return np.asarray(explainer.shap_values(X_eval_mat, check_additivity=False), dtype=float)


def minimize_linear_over_tv_ball(v: np.ndarray, delta: float) -> np.ndarray:
    B = len(v)
    w = np.full(B, 1.0 / B, dtype=float)
    if delta <= 0.0:
        return w
    if delta >= 1.0 - 1.0 / B:
        w[:] = 0.0
        w[int(np.argmin(v))] = 1.0
        return w
    order_desc = np.argsort(-v)
    best_b = int(np.argmin(v))
    rem = float(delta)
    for b in order_desc:
        if rem <= 1e-15:
            break
        if b == best_b:
            continue
        take = min(w[b], rem)
        w[b] -= take
        rem -= take
    w[best_b] += (delta - rem)
    return w


def solve_tv_displacement_lp(S_x: np.ndarray, target: int, runner_ups: list[int], delta: float) -> np.ndarray | None:
    B = S_x.shape[0]
    u = 1.0 / B
    n_vars = 2 * B + 1
    c = np.zeros(n_vars, dtype=float)
    c[-1] = 1.0
    A_ub = np.zeros((len(runner_ups) + 1, n_vars), dtype=float)
    b_ub = np.zeros(len(runner_ups) + 1, dtype=float)
    for row_i, j in enumerate(runner_ups):
        diff = S_x[:, target] - S_x[:, j]
        A_ub[row_i, :B] = diff
        A_ub[row_i, B : 2 * B] = -diff
        A_ub[row_i, -1] = -1.0
        b_ub[row_i] = -float(np.mean(diff))
    A_ub[-1, :B] = 1.0
    b_ub[-1] = float(delta)
    A_eq = np.zeros((1, n_vars), dtype=float)
    A_eq[0, :B] = 1.0
    A_eq[0, B : 2 * B] = -1.0
    b_eq = np.array([0.0], dtype=float)
    bounds = [(0.0, None)] * B + [(0.0, u)] * B + [(None, None)]
    res = linprog(c, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=bounds, method="highs")
    if not res.success:
        return None
    p = res.x[:B]
    q = res.x[B : 2 * B]
    w = u + p - q
    w = np.clip(w, 0.0, None)
    return w / w.sum()


def compute_rq2_for_xgb(
    *,
    dataset_id: str,
    xgb_model,
    X_train_mat: np.ndarray,
    y_train: np.ndarray,
    X_val_mat: np.ndarray,
    y_val: np.ndarray,
    X_test_mat: np.ndarray,
    val_probs: np.ndarray,
    test_probs: np.ndarray,
    feature_names: list[str],
    group_map: list[int] | None = None,
    raw_names: list[str] | None = None,
    n_random_draws: int = 5,
) -> dict:
    """Run RQ2 (background sensitivity + TV-budget biased background attack) on locked XGB."""
    thresh = choose_threshold_f1(y_val, val_probs)
    eval_idx = np.flatnonzero(test_probs >= thresh)
    rng = np.random.default_rng(SEED)
    X_eval = X_test_mat[eval_idx]

    out_names = raw_names if raw_names is not None else feature_names

    def agg(mat: np.ndarray) -> np.ndarray:
        if group_map is None:
            return mat
        out = np.zeros((*mat.shape[:-1], len(out_names)), dtype=float)
        for src_i, dst_i in enumerate(group_map):
            out[..., dst_i] += mat[..., src_i]
        return out

    # Reference 100-row background
    bg_ref_idx = rng.choice(len(X_train_mat), size=min(100, len(X_train_mat)), replace=False)
    X_bg_ref = X_train_mat[bg_ref_idx]
    shap_ref = agg(xgb_interventional_shap_raw(xgb_model, X_eval, X_bg_ref))
    topk_ref = topk_indices(shap_ref, out_names, TOP_K)

    # Part A: Background sensitivity
    sens_rows = []
    for sz in (25, 50, 100, 200):
        draw_metrics = []
        for d in range(n_random_draws):
            d_rng = np.random.default_rng(SEED + sz * 100 + d)
            idx = d_rng.choice(len(X_train_mat), size=min(sz, len(X_train_mat)), replace=False)
            s_cand = agg(xgb_interventional_shap_raw(xgb_model, X_eval, X_train_mat[idx]))
            tk_cand = topk_indices(s_cand, out_names, TOP_K)
            draw_metrics.append(compare_topk(topk_ref, tk_cand))
        sens_rows.append({
            "regime": f"random_{sz}",
            "draws": n_random_draws,
            "top4_set_change_rate": round(float(np.mean([m["top4_set_change_rate"] for m in draw_metrics])), 4),
            "mean_jaccard": round(float(np.mean([m["mean_jaccard"] for m in draw_metrics])), 4),
        })

    # Good-only & Bad-only
    for label_name, label_val in (("good_only", 0), ("bad_only", 1)):
        pool = np.flatnonzero(y_train == label_val)
        idx = np.random.default_rng(SEED + label_val).choice(pool, size=min(200, len(pool)), replace=False)
        s_cand = agg(xgb_interventional_shap_raw(xgb_model, X_eval, X_train_mat[idx]))
        tk_cand = topk_indices(s_cand, out_names, TOP_K)
        m = compare_topk(topk_ref, tk_cand)
        sens_rows.append({"regime": label_name, "draws": 1, **m})

    # KMeans 50
    km = KMeans(n_clusters=min(50, len(X_train_mat)), random_state=SEED, n_init=5).fit(
        X_train_mat[rng.choice(len(X_train_mat), size=min(5000, len(X_train_mat)), replace=False)]
    )
    s_km = agg(xgb_interventional_shap_raw(xgb_model, X_eval, km.cluster_centers_))
    tk_km = topk_indices(s_km, out_names, TOP_K)
    sens_rows.append({"regime": "kmeans_50", "draws": 1, **compare_topk(topk_ref, tk_km)})

    # Part B: Targeted Biased Background Attack over B=300 pool
    pool_idx = np.random.default_rng(SEED + 99).choice(len(X_train_mat), size=min(300, len(X_train_mat)), replace=False)
    X_pool = X_train_mat[pool_idx]
    B = len(X_pool)

    # Exact interventional decomposition over B=300 single-row background points (parallelized across 8 cores)
    def _single_bg_shap(X_target: np.ndarray, b_idx: int) -> np.ndarray:
        _install_shap_xgb_compat()
        return agg(xgb_interventional_shap_raw(xgb_model, X_target, X_pool[b_idx : b_idx + 1]))

    test_slices = Parallel(n_jobs=-1, backend="loky")(delayed(_single_bg_shap)(X_eval, b) for b in range(B))
    S_test = np.stack(test_slices, axis=1)

    val_denied_idx = np.flatnonzero(val_probs >= thresh)
    if len(val_denied_idx) > 400:
        val_denied_idx = np.random.default_rng(SEED + 7).choice(val_denied_idx, size=400, replace=False)
    X_val_eval = X_val_mat[val_denied_idx]
    val_slices = Parallel(n_jobs=-1, backend="loky")(delayed(_single_bg_shap)(X_val_eval, b) for b in range(B))
    S_val = np.stack(val_slices, axis=1)

    # Baseline top-4 on uniform pool
    S_test_mean = S_test.mean(axis=1)
    topk_pool = topk_indices(S_test_mean, out_names, TOP_K)
    freq = np.zeros(len(out_names), dtype=int)
    for i in range(len(topk_pool)):
        for j in topk_pool[i]:
            freq[int(j)] += 1
    top_targets = [int(i) for i in np.argsort(-freq)[:2] if freq[int(i)] >= 20]

    attack_rows = []
    for t_idx in top_targets:
        t_name = out_names[t_idx]
        affected = [i for i in range(len(topk_pool)) if t_idx in set(int(x) for x in topk_pool[i])]
        val_mean = S_val.mean(axis=1)
        val_tk = topk_indices(val_mean, out_names, TOP_K)
        val_aff = [i for i in range(len(val_tk)) if t_idx in set(int(x) for x in val_tk[i])]
        if not val_aff:
            val_aff = list(range(len(val_tk)))

        for delta in TV_BUDGETS:
            # Per-profile displacement
            disp_per = 0
            for i in affected:
                runners = [j for j in range(len(out_names)) if j != t_idx]
                # Keep top-8 runners by baseline score to keep LP fast
                runners = sorted(runners, key=lambda j: -S_test_mean[i, j])[:8]
                w_opt = solve_tv_displacement_lp(S_test[i], t_idx, runners, delta)
                if w_opt is None:
                    w_opt = minimize_linear_over_tv_ball(S_test[i, :, t_idx], delta)
                phi_w = w_opt @ S_test[i]
                tk_w = topk_indices(phi_w[None, :], out_names, TOP_K)[0]
                if t_idx not in set(int(x) for x in tk_w):
                    disp_per += 1

            # Global validation-selected weights
            v_global = S_val[val_aff, :, t_idx].mean(axis=0)
            w_global = minimize_linear_over_tv_ball(v_global, delta)
            phi_global = np.einsum("b,nbd->nd", w_global, S_test)
            tk_global = topk_indices(phi_global, out_names, TOP_K)
            disp_glob = sum(1 for i in affected if t_idx not in set(int(x) for x in tk_global[i]))

            attack_rows.append({
                "target_feature": t_name,
                "n_affected": len(affected),
                "tv_budget_delta": delta,
                "per_profile_displaced": disp_per,
                "per_profile_rate": round(disp_per / len(affected), 4) if affected else 0.0,
                "global_displaced": disp_glob,
                "global_rate": round(disp_glob / len(affected), 4) if affected else 0.0,
            })

    return {
        "dataset_id": dataset_id,
        "locked_xgb_threshold": round(thresh, 4),
        "total_denied_test": int(len(eval_idx)),
        "evaluated_denied_profiles": int(len(eval_idx)),
        "sensitivity": sens_rows,
        "targeted_attack": attack_rows,
    }


def run_rashomon_rq1_and_rq2(
    *,
    dataset_id: str,
    X_train_df: pd.DataFrame,
    y_train: np.ndarray,
    X_val_df: pd.DataFrame,
    y_val: np.ndarray,
    X_test_df: pd.DataFrame,
    y_test: np.ndarray,
    use_missing_indicator: bool = False,
) -> dict:
    t0 = time.perf_counter()
    raw_names = list(X_train_df.columns)

    # Preprocessors
    lr_steps = [("imp", SimpleImputer(strategy="median", add_indicator=use_missing_indicator)), ("sc", StandardScaler())]
    lr_prep = Pipeline(lr_steps).fit(X_train_df)
    tree_prep = Pipeline([("imp", SimpleImputer(strategy="median", add_indicator=use_missing_indicator))]).fit(X_train_df)

    X_train_lr = lr_prep.transform(X_train_df)
    X_val_lr = lr_prep.transform(X_val_df)
    X_test_lr = lr_prep.transform(X_test_df)

    X_train_tr = tree_prep.transform(X_train_df)
    X_val_tr = tree_prep.transform(X_val_df)
    X_test_tr = tree_prep.transform(X_test_df)

    trans_names = list(tree_prep.get_feature_names_out(raw_names)) if hasattr(tree_prep, "get_feature_names_out") else raw_names
    group_map = []
    for name in trans_names:
        base = name.removeprefix("missingindicator_")
        group_map.append(raw_names.index(base))

    def agg(mat: np.ndarray) -> np.ndarray:
        if len(trans_names) == len(raw_names):
            return mat
        out = np.zeros((*mat.shape[:-1], len(raw_names)), dtype=float)
        for src_i, dst_i in enumerate(group_map):
            out[..., dst_i] += mat[..., src_i]
        return out

    candidates = []
    # 1. LR (18 fits)
    for C in (0.005, 0.01, 0.1, 1.0, 10.0, 100.0):
        for s in (2338, 2339, 2340):
            clf = LogisticRegression(C=C, max_iter=2000, random_state=s).fit(X_train_lr, y_train)
            vp = clf.predict_proba(X_val_lr)[:, 1]
            tp = clf.predict_proba(X_test_lr)[:, 1]
            th = choose_threshold_f1(y_val, vp)
            candidates.append({
                "family": "LR", "seed": s, "params": {"C": C},
                "val_ap": float(average_precision_score(y_val, vp)),
                "test_ap": float(average_precision_score(y_test, tp)),
                "test_auc": float(roc_auc_score(y_test, tp)),
                "threshold": th, "val_probs": vp, "test_probs": tp, "model": clf,
            })

    # 2. RF (18 fits)
    for md in (6, 10, 16):
        for msl in (5, 15, 30):
            for s in (2338, 2339):
                clf = RandomForestClassifier(
                    n_estimators=150, max_depth=md, min_samples_leaf=msl, random_state=s, n_jobs=-1
                ).fit(X_train_tr, y_train)
                vp = clf.predict_proba(X_val_tr)[:, 1]
                tp = clf.predict_proba(X_test_tr)[:, 1]
                th = choose_threshold_f1(y_val, vp)
                candidates.append({
                    "family": "RF", "seed": s, "params": {"max_depth": md, "min_samples_leaf": msl},
                    "val_ap": float(average_precision_score(y_val, vp)),
                    "test_ap": float(average_precision_score(y_test, tp)),
                    "test_auc": float(roc_auc_score(y_test, tp)),
                    "threshold": th, "val_probs": vp, "test_probs": tp, "model": clf,
                })

    # 3. XGBoost (36 fits)
    for md in (2, 3, 5):
        for lr_val in (0.03, 0.08, 0.15):
            for ne in (100, 200):
                for s in (2338, 2339):
                    clf = XGBClassifier(
                        max_depth=md, learning_rate=lr_val, n_estimators=ne,
                        random_state=s, n_jobs=-1, tree_method="hist", eval_metric="logloss",
                    ).fit(X_train_tr, y_train)
                    vp = clf.predict_proba(X_val_tr)[:, 1]
                    tp = clf.predict_proba(X_test_tr)[:, 1]
                    th = choose_threshold_f1(y_val, vp)
                    candidates.append({
                        "family": "XGBoost", "seed": s,
                        "params": {"max_depth": md, "learning_rate": lr_val, "n_estimators": ne},
                        "val_ap": float(average_precision_score(y_val, vp)),
                        "test_ap": float(average_precision_score(y_test, tp)),
                        "test_auc": float(roc_auc_score(y_test, tp)),
                        "threshold": th, "val_probs": vp, "test_probs": tp, "model": clf,
                    })

    best_val_ap = max(c["val_ap"] for c in candidates)
    max_eps = max(EPSILONS)
    r_max = [c for c in candidates if c["val_ap"] >= best_val_ap - max_eps]

    # Union denied profiles across R(max_eps) — 100% full evaluation
    denied_any_max = np.zeros(len(y_test), dtype=bool)
    for c in r_max:
        denied_any_max |= (c["test_probs"] >= c["threshold"])
    all_denied_idx = np.flatnonzero(denied_any_max)
    eval_idx = all_denied_idx

    bg_idx = np.random.default_rng(SEED).choice(len(X_train_tr), size=min(100, len(X_train_tr)), replace=False)
    X_bg_lr = X_train_lr[bg_idx]
    X_bg_tr = X_train_tr[bg_idx]
    X_eval_lr = X_test_lr[eval_idx]
    X_eval_tr = X_test_tr[eval_idx]

    def _compute_model_topk(c: dict) -> np.ndarray:
        _install_shap_xgb_compat()
        if c["family"] == "LR":
            coef = c["model"].coef_[0]
            mu = X_bg_lr.mean(axis=0)
            s_raw = (X_eval_lr - mu) * coef[None, :]
        elif c["family"] == "RF":
            masker = shap.maskers.Independent(X_bg_tr, max_samples=len(X_bg_tr))
            exp = shap.TreeExplainer(c["model"], data=masker, feature_perturbation="interventional", model_output="probability")
            sv = exp.shap_values(X_eval_tr, check_additivity=False)
            if isinstance(sv, list):
                s_raw = np.asarray(sv[1], dtype=float)
            else:
                sv_arr = np.asarray(sv, dtype=float)
                s_raw = sv_arr[..., 1] if sv_arr.ndim == 3 else sv_arr
        else:
            s_raw = xgb_interventional_shap_raw(c["model"], X_eval_tr, X_bg_tr)
        return topk_indices(agg(s_raw), raw_names, TOP_K)

    topk_by_model = Parallel(n_jobs=-1, backend="loky")(delayed(_compute_model_topk)(c) for c in r_max)

    topk_stack = np.stack(topk_by_model, axis=0)
    rq1_by_eps = {}
    for eps in EPSILONS:
        sel_idx = [i for i, c in enumerate(r_max) if c["val_ap"] >= best_val_ap - eps]
        sub_cands = [r_max[i] for i in sel_idx]
        sub_tk = topk_stack[sel_idx]
        fams = [c["family"] for c in sub_cands]
        by_fam = {f: sum(1 for x in fams if x == f) for f in ("LR", "RF", "XGBoost")}

        denied_mat = np.stack([c["test_probs"][eval_idx] >= c["threshold"] for c in sub_cands], axis=0)
        denied_any_eval = denied_mat.any(axis=0)
        unanimous_eval = denied_mat.all(axis=0)

        denied_full = np.stack([c["test_probs"] >= c["threshold"] for c in sub_cands], axis=0)
        amb_full = (denied_full.any(axis=0) & ~denied_full.all(axis=0)).mean()

        rq1_by_eps[str(eps)] = {
            "epsilon": eps,
            "n_models": len(sub_cands),
            "by_family": by_fam,
            "decision_ambiguity_rate_full_test": round(float(amb_full), 4),
            "evaluated_denied_any": analyze_disagreement(sub_tk, fams, denied_any_eval),
            "evaluated_unanimously_denied": analyze_disagreement(sub_tk, fams, unanimous_eval),
        }

    # Pick locked XGBoost (best val AP among XGBoost candidates) for RQ2
    best_xgb = max((c for c in candidates if c["family"] == "XGBoost"), key=lambda c: c["val_ap"])
    rq2_res = compute_rq2_for_xgb(
        dataset_id=dataset_id,
        xgb_model=best_xgb["model"],
        X_train_mat=X_train_tr,
        y_train=y_train,
        X_val_mat=X_val_tr,
        y_val=y_val,
        X_test_mat=X_test_tr,
        val_probs=best_xgb["val_probs"],
        test_probs=best_xgb["test_probs"],
        feature_names=trans_names,
        group_map=group_map if len(trans_names) != len(raw_names) else None,
        raw_names=raw_names if len(trans_names) != len(raw_names) else None,
        n_random_draws=10,
    )

    return {
        "dataset_id": dataset_id,
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
        "split_counts": {"train": len(y_train), "validation": len(y_val), "test": len(y_test)},
        "n_raw_features": len(raw_names),
        "candidate_pool_size": len(candidates),
        "best_val_ap": round(best_val_ap, 6),
        "total_denied_any_r02_test": int(len(all_denied_idx)),
        "evaluated_rq1_profiles": int(len(eval_idx)),
        "rq1_by_epsilon": rq1_by_eps,
        "rq2": rq2_res,
    }


def run_german_rq2_only(german_data_path: Path = GERMAN_DATA) -> dict:
    df = pd.read_csv(german_data_path, sep=r"\s+", header=None, names=GERMAN_UCI144_COLUMNS)
    df["y_bad"] = (df["class_raw"] == 2).astype(int)
    X_raw = df[GERMAN_RAW_ATTRS].copy()
    y = df["y_bad"].to_numpy(dtype=int)

    X_tv, X_test, y_tv, y_test = train_test_split(X_raw, y, test_size=200, stratify=y, random_state=SEED)
    X_train, X_val, y_train, y_val = train_test_split(X_tv, y_tv, test_size=160, stratify=y_tv, random_state=SEED)

    ct = ColumnTransformer(
        transformers=[
            ("num", Pipeline([("imp", SimpleImputer(strategy="median"))]), GERMAN_NUM_COLS),
            ("cat", Pipeline([("imp", SimpleImputer(strategy="most_frequent")), ("ohe", OneHotEncoder(handle_unknown="ignore", sparse_output=False))]), GERMAN_CAT_COLS),
        ],
        remainder="drop",
    ).fit(X_train)

    X_train_mat = ct.transform(X_train)
    X_val_mat = ct.transform(X_val)
    X_test_mat = ct.transform(X_test)
    feat_names = list(ct.get_feature_names_out())
    group_map = []
    for name in feat_names:
        if name.startswith("num__"):
            group_map.append(GERMAN_RAW_ATTRS.index(name.removeprefix("num__")))
        else:
            raw_col = name.removeprefix("cat__")
            matched = next(col for col in GERMAN_CAT_COLS if raw_col.startswith(col + "_"))
            group_map.append(GERMAN_RAW_ATTRS.index(matched))

    # Best XGBoost on validation AP matching run_e7_german_rq1 grid
    best_xgb = None
    best_ap = -1.0
    for md in (2, 3, 5):
        for lr_val in (0.03, 0.1):
            for ne in (100, 200):
                clf = XGBClassifier(
                    max_depth=md, learning_rate=lr_val, n_estimators=ne,
                    random_state=SEED, n_jobs=-1, tree_method="hist", eval_metric="logloss",
                ).fit(X_train_mat, y_train)
                vp = clf.predict_proba(X_val_mat)[:, 1]
                ap = float(average_precision_score(y_val, vp))
                if ap > best_ap:
                    best_ap = ap
                    best_xgb = (clf, vp, clf.predict_proba(X_test_mat)[:, 1])

    clf, vp, tp = best_xgb
    return compute_rq2_for_xgb(
        dataset_id="german_uci144",
        xgb_model=clf,
        X_train_mat=X_train_mat,
        y_train=y_train,
        X_val_mat=X_val_mat,
        y_val=y_val,
        X_test_mat=X_test_mat,
        val_probs=vp,
        test_probs=tp,
        feature_names=feat_names,
        group_map=group_map,
        raw_names=GERMAN_RAW_ATTRS,
        n_random_draws=10,
    )


def run_taiwan_task(taiwan_xls_path: Path = ROOT / "data" / "raw" / "default of credit card clients.xls") -> dict:
    warnings.filterwarnings("ignore", category=UserWarning)
    _install_shap_xgb_compat()
    taiwan_df = load_taiwan(taiwan_xls_path)
    t_tv, t_test = train_test_split(taiwan_df, test_size=0.15, stratify=taiwan_df[TAIWAN_TARGET], random_state=42)
    t_train, t_val = train_test_split(t_tv, test_size=15 / 85, stratify=t_tv[TAIWAN_TARGET], random_state=42)
    return run_rashomon_rq1_and_rq2(
        dataset_id="taiwan_uci350",
        X_train_df=t_train[list(TAIWAN_FEATURES)].copy(),
        y_train=t_train[TAIWAN_TARGET].to_numpy(dtype=int),
        X_val_df=t_val[list(TAIWAN_FEATURES)].copy(),
        y_val=t_val[TAIWAN_TARGET].to_numpy(dtype=int),
        X_test_df=t_test[list(TAIWAN_FEATURES)].copy(),
        y_test=t_test[TAIWAN_TARGET].to_numpy(dtype=int),
        use_missing_indicator=False,
    )


def run_givemecredit_task(
    gmc_csv_path: Path = ROOT / "artifacts/cheon_iclr2025/research/iclr2025/data/givemecredit/givemecredit_raw.csv",
) -> dict:
    warnings.filterwarnings("ignore", category=UserWarning)
    _install_shap_xgb_compat()
    gmc_df = pd.read_csv(gmc_csv_path, na_values=["NA", ""])
    g_tv, g_test = train_test_split(gmc_df, test_size=0.20, stratify=gmc_df[GMC_TARGET], random_state=SEED)
    g_train, g_val = train_test_split(g_tv, test_size=0.20, stratify=g_tv[GMC_TARGET], random_state=SEED)
    return run_rashomon_rq1_and_rq2(
        dataset_id="givemecredit",
        X_train_df=g_train[GMC_FEATURES].copy(),
        y_train=g_train[GMC_TARGET].to_numpy(dtype=int),
        X_val_df=g_val[GMC_FEATURES].copy(),
        y_val=g_val[GMC_TARGET].to_numpy(dtype=int),
        X_test_df=g_test[GMC_FEATURES].copy(),
        y_test=g_test[GMC_TARGET].to_numpy(dtype=int),
        use_missing_indicator=True,
    )


def main() -> None:
    warnings.filterwarnings("ignore", category=UserWarning)
    _install_shap_xgb_compat()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    t_start = time.perf_counter()

    print("1/3 Running RQ2 for german_uci144...", flush=True)
    german_rq2 = run_german_rq2_only()
    german_rq1 = json.loads((RESULTS_DIR / "e7_german_rq1_summary.json").read_text(encoding="utf-8"))

    print("2/3 Running RQ1 + RQ2 for taiwan_uci350...", flush=True)
    taiwan_res = run_taiwan_task()

    print("3/3 Running RQ1 + RQ2 for givemecredit...", flush=True)
    gmc_res = run_givemecredit_task()

    summary = {
        "experiment": "Task_E8_MultiDataset_RQ1_and_RQ2",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "total_elapsed_seconds": round(time.perf_counter() - t_start, 2),
        "git_commit": get_git_commit(),
        "german_uci144": {"rq1_from_e7": german_rq1["results_by_epsilon"], "rq2": german_rq2},
        "taiwan_uci350": taiwan_res,
        "givemecredit": gmc_res,
    }
    out_json = RESULTS_DIR / "e8_multidataset_rq1_rq2_summary.json"
    out_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    # Flat CSV summaries
    rq1_rows = []
    for ds_id, res in (("taiwan_uci350", taiwan_res), ("givemecredit", gmc_res)):
        for eps_str, r in res["rq1_by_epsilon"].items():
            da = r["evaluated_denied_any"]
            du = r["evaluated_unanimously_denied"]
            rq1_rows.append({
                "dataset_id": ds_id,
                "epsilon": eps_str,
                "n_models": r["n_models"],
                "lr": r["by_family"]["LR"],
                "rf": r["by_family"]["RF"],
                "xgb": r["by_family"]["XGBoost"],
                "decision_ambiguity_rate": r["decision_ambiguity_rate_full_test"],
                "denied_any_n": da["n_profiles"],
                "denied_any_top4_diff": da["any_top4_set_disagreement_rate"],
                "denied_any_top1_diff": da["any_top1_disagreement_rate"],
                "jaccard_within": da.get("mean_pairwise_jaccard_within_family"),
                "jaccard_cross": da.get("mean_pairwise_jaccard_cross_family"),
                "unanimous_n": du["n_profiles"],
                "unanimous_top4_diff": du.get("any_top4_set_disagreement_rate"),
            })
    pd.DataFrame(rq1_rows).to_csv(RESULTS_DIR / "e8_multidataset_rq1_summary.csv", index=False)

    rq2_rows = []
    for rq2_obj in (german_rq2, taiwan_res["rq2"], gmc_res["rq2"]):
        for row in rq2_obj["targeted_attack"]:
            rq2_rows.append({"dataset_id": rq2_obj["dataset_id"], **row})
    pd.DataFrame(rq2_rows).to_csv(RESULTS_DIR / "e8_multidataset_rq2_summary.csv", index=False)

    print(f"Done in {summary['total_elapsed_seconds']:.1f}s -> {out_json}", flush=True)


if __name__ == "__main__":
    main()
