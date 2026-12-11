"""Task B3 & Task B4 (E4 / RQ2) — Background sensitivity, SHAP rerun multiplicity,
and Stealthily Biased Background Attack (Laberge et al., ICLR 2023) on the locked
HELOC XGBoost model (`XGB.joblib`, selected by Validation AP).
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time
import warnings

import joblib
import numpy as np
import pandas as pd
from scipy.optimize import linprog
import shap
from sklearn.cluster import KMeans
import xgboost as xgb

ROOT = Path(__file__).resolve().parents[1]
HELOC_DIR = ROOT / "artifacts" / "heloc_standard_v1"
RESULTS_DIR = ROOT / "results"
TOP_K = 4
TV_BUDGETS = (0.05, 0.10, 0.20, 0.30, 0.50, 1.00)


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


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def get_git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


def topk_indices(shap_mat: np.ndarray, item_names: list[str], k: int = TOP_K) -> np.ndarray:
    N, D = shap_mat.shape
    name_order = np.argsort(np.array(item_names, dtype=object))
    inv_rank = np.empty(D, dtype=np.int32)
    inv_rank[name_order] = np.arange(D, dtype=np.int32)
    out = np.empty((N, k), dtype=np.int16)
    for i in range(N):
        out[i] = np.lexsort((inv_rank, -shap_mat[i]))[:k]
    return out


def aggregate_to_concepts(shap_43: np.ndarray, feat_to_concept: list[int], n_concepts: int) -> np.ndarray:
    out = np.zeros((*shap_43.shape[:-1], n_concepts), dtype=float)
    for f_idx, c_idx in enumerate(feat_to_concept):
        out[..., c_idx] += shap_43[..., f_idx]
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


def xgb_interventional_shap(model_obj, X_eval: pd.DataFrame, X_bg: pd.DataFrame) -> np.ndarray:
    masker = shap.maskers.Independent(X_bg, max_samples=len(X_bg))
    explainer = shap.TreeExplainer(
        model_obj,
        data=masker,
        feature_perturbation="interventional",
        model_output="raw",
    )
    return np.asarray(explainer.shap_values(X_eval, check_additivity=False), dtype=float)


def minimize_linear_over_tv_ball(v: np.ndarray, delta: float) -> np.ndarray:
    """Exact minimizer of w^T v over simplex w >= 0, sum(w) = 1, TV(w, 1/B) <= delta."""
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
    """Solve LP: minimize gamma s.t. (S_x[:, target] - S_x[:, j])^T w <= gamma for j in runner_ups,
    w >= 0, sum(w) = 1, 0.5 * sum(|w - 1/B|) <= delta.
    Written via w = u + p - q (p, q >= 0, sum(p) = sum(q) <= delta, q <= u).
    """
    B = S_x.shape[0]
    u = 1.0 / B
    # Variables: [p (B), q (B), gamma (1)] -> total 2B + 1
    n_vars = 2 * B + 1
    c = np.zeros(n_vars, dtype=float)
    c[-1] = 1.0

    # Inequalities A_ub x <= b_ub
    # 1. For each j in runner_ups: (v_t - v_j)^T (p - q) - gamma <= -(v_t - v_j)^T u
    # 2. sum(p) <= delta
    A_ub = np.zeros((len(runner_ups) + 1, n_vars), dtype=float)
    b_ub = np.zeros(len(runner_ups) + 1, dtype=float)
    for row_i, j in enumerate(runner_ups):
        diff = S_x[:, target] - S_x[:, j]
        A_ub[row_i, :B] = diff
        A_ub[row_i, B : 2 * B] = -diff
        A_ub[row_i, -1] = -1.0
        b_ub[row_i] = -float(diff.mean())
    A_ub[-1, :B] = 1.0
    b_ub[-1] = float(delta)

    # Equality: sum(p) - sum(q) = 0
    A_eq = np.zeros((1, n_vars), dtype=float)
    A_eq[0, :B] = 1.0
    A_eq[0, B : 2 * B] = -1.0
    b_eq = np.array([0.0], dtype=float)

    bounds = [(0.0, 1.0 - u)] * B + [(0.0, u)] * B + [(None, None)]
    res = linprog(c, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=bounds, method="highs")
    if not res.success:
        return None
    p = res.x[:B]
    q = res.x[B : 2 * B]
    w = np.clip(u + p - q, 0.0, 1.0)
    w /= w.sum()
    return w


def is_displaced(phi: np.ndarray, target: int, item_names: list[str], k: int = TOP_K) -> bool:
    top_k = topk_indices(phi.reshape(1, -1), item_names, k)[0]
    return int(target) not in set(int(x) for x in top_k)


def main() -> None:
    warnings.filterwarnings("ignore")
    _install_shap_xgb_compat()
    t0 = time.perf_counter()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    man = json.loads((HELOC_DIR / "manifest.json").read_text(encoding="utf-8"))
    features: list[str] = man["feature_order"]
    threshold = float(man["selected_threshold"])

    feat_df = pd.read_csv(ROOT / "data/cards/heloc_features.csv")
    immutable_43 = {i for i, f in enumerate(features) if not bool(feat_df.loc[feat_df["feature_name"] == f, "cheon_actionable"].iloc[0])}
    concept_names = sorted(feat_df["raw_source_column"].unique().tolist())
    concept_to_idx = {c: idx for idx, c in enumerate(concept_names)}
    feat_to_concept = [concept_to_idx[str(feat_df.loc[feat_df["feature_name"] == f, "raw_source_column"].iloc[0])] for f in features]
    C = len(concept_names)

    train_df = pd.read_csv(HELOC_DIR / "data/train.csv")
    val_df = pd.read_csv(HELOC_DIR / "data/validation.csv")
    test_df = pd.read_csv(HELOC_DIR / "data/test.csv")
    bg_ref_df = pd.read_csv(HELOC_DIR / "data/xai_background.csv")

    X_train, y_train = train_df[features], train_df["label"].to_numpy(dtype=int)
    X_val = val_df[features]
    X_test = test_df[features]
    X_bg_ref = bg_ref_df[features]

    xgb_model = joblib.load(HELOC_DIR / "models/XGB.joblib")
    p_test = xgb_model.predict_proba(X_test)[:, 1]
    denied_mask = p_test >= threshold
    X_denied = X_test[denied_mask].reset_index(drop=True)
    n_denied = len(X_denied)

    p_val = xgb_model.predict_proba(X_val)[:, 1]
    X_val_denied = X_val[p_val >= threshold].reset_index(drop=True)

    print(f"=== Task B3 (E4 Part 1): Background Sensitivity & Rerun Variance on XGB (n_denied={n_denied}) ===", flush=True)
    shap_ref = xgb_interventional_shap(xgb_model, X_denied, X_bg_ref)
    ref_top4_43 = topk_indices(shap_ref, features, TOP_K)
    ref_top4_14 = topk_indices(aggregate_to_concepts(shap_ref, feat_to_concept, C), concept_names, TOP_K)

    bg_rows = []

    def eval_bg(strategy: str, label: str, bg_size: int, seed: int, shap_mat: np.ndarray) -> None:
        t4_43 = topk_indices(shap_mat, features, TOP_K)
        t4_14 = topk_indices(aggregate_to_concepts(shap_mat, feat_to_concept, C), concept_names, TOP_K)
        m43 = compare_topk(ref_top4_43, t4_43, TOP_K)
        m14 = compare_topk(ref_top4_14, t4_14, TOP_K)
        imm_counts = np.array([sum(1 for f in row if int(f) in immutable_43) for row in t4_43])
        bg_rows.append({
            "strategy": strategy,
            "config_label": label,
            "background_rows": int(bg_size),
            "seed": int(seed),
            "feat43_top4_change_rate": m43["top4_set_change_rate"],
            "feat43_top1_change_rate": m43["top1_change_rate"],
            "feat43_mean_jaccard": m43["mean_jaccard"],
            "feat43_mean_overlap": m43["mean_top4_overlap"],
            "concept14_top4_change_rate": m14["top4_set_change_rate"],
            "concept14_top1_change_rate": m14["top1_change_rate"],
            "concept14_mean_jaccard": m14["mean_jaccard"],
            "mean_immutable_share_top4": round(float((imm_counts / TOP_K).mean()), 4),
            "all_top4_immutable_rate": round(float((imm_counts == TOP_K).mean()), 4),
        })

    # Reference itself (sanity check = 0% change)
    eval_bg("locked_reference", "xai_background_100", len(X_bg_ref), 2338, shap_ref)

    # 1. Random training samples: sizes {25, 50, 100, 200} x 10 seeds
    for size in (25, 50, 100, 200):
        for seed in range(2338, 2348):
            rng = np.random.default_rng(seed)
            idx = rng.choice(len(X_train), size=size, replace=False)
            sm = xgb_interventional_shap(xgb_model, X_denied, X_train.iloc[idx])
            eval_bg(f"random_{size}", f"random_{size}_s{seed}", size, seed, sm)

    # 2. K-means cluster centroids (k=50, 100)
    for k_cl in (50, 100):
        km = KMeans(n_clusters=k_cl, random_state=2338, n_init=10).fit(X_train.to_numpy(dtype=float))
        bg_km = pd.DataFrame(km.cluster_centers_, columns=features)
        sm = xgb_interventional_shap(xgb_model, X_denied, bg_km)
        eval_bg(f"kmeans_{k_cl}", f"kmeans_{k_cl}_s2338", k_cl, 2338, sm)

    # 3. Good-only (approved / label=0) backgrounds
    X_good = X_train[y_train == 0].reset_index(drop=True)
    for seed in range(2338, 2343):
        rng = np.random.default_rng(seed)
        idx = rng.choice(len(X_good), size=100, replace=False)
        sm = xgb_interventional_shap(xgb_model, X_denied, X_good.iloc[idx])
        eval_bg("good_only_100", f"good_only_100_s{seed}", 100, seed, sm)
    sm_good_all = xgb_interventional_shap(xgb_model, X_denied, X_good)
    eval_bg("good_only_all", "good_only_all_1745", len(X_good), 2338, sm_good_all)

    # 4. Bad-only (denied / label=1) backgrounds
    X_bad = X_train[y_train == 1].reset_index(drop=True)
    for seed in range(2338, 2343):
        rng = np.random.default_rng(seed)
        idx = rng.choice(len(X_bad), size=100, replace=False)
        sm = xgb_interventional_shap(xgb_model, X_denied, X_bad.iloc[idx])
        eval_bg("bad_only_100", f"bad_only_100_s{seed}", 100, seed, sm)
    sm_bad_all = xgb_interventional_shap(xgb_model, X_denied, X_bad)
    eval_bg("bad_only_all", "bad_only_all_1994", len(X_bad), 2338, sm_bad_all)

    # 5. Native tree-path-dependent TreeSHAP (vs interventional reference)
    d_den = xgb.DMatrix(X_denied)
    sm_tpd = xgb_model.get_booster().predict(d_den, pred_contribs=True, approx_contribs=False)[:, :-1]
    eval_bg("tree_path_dependent", "native_tpd_treeshap", 0, 2338, sm_tpd)

    bg_df = pd.DataFrame(bg_rows)
    bg_df.to_csv(RESULTS_DIR / "e4_rq2_background_sensitivity.csv", index=False)

    # 6. SHAP Rerun Multiplicity (Hwang et al., 2026): stochastic PermutationExplainer across 5 seeds on 100 denied profiles
    print("  Running SHAP rerun multiplicity check (PermutationExplainer, 5 seeds x 100 denied profiles)...", flush=True)
    rng_sub = np.random.default_rng(2338)
    sub_idx = np.sort(rng_sub.choice(n_denied, size=100, replace=False))
    X_sub = X_denied.iloc[sub_idx].reset_index(drop=True)
    f_margin = lambda x: xgb_model.get_booster().predict(xgb.DMatrix(pd.DataFrame(x, columns=features)), output_margin=True)

    perm_top4_43 = []
    perm_top4_14 = []
    rerun_rows = []
    for seed in (2338, 2339, 2340, 2341, 2342):
        expl_p = shap.PermutationExplainer(f_margin, X_bg_ref.to_numpy(dtype=float), seed=seed)
        sv_p = np.asarray(expl_p(X_sub.to_numpy(dtype=float), max_evals=250, silent=True).values, dtype=float)
        t43 = topk_indices(sv_p, features, TOP_K)
        t14 = topk_indices(aggregate_to_concepts(sv_p, feat_to_concept, C), concept_names, TOP_K)
        perm_top4_43.append(t43)
        perm_top4_14.append(t14)
        vs_exact_43 = compare_topk(ref_top4_43[sub_idx], t43, TOP_K)
        vs_exact_14 = compare_topk(ref_top4_14[sub_idx], t14, TOP_K)
        rerun_rows.append({
            "explainer": "PermutationExplainer(max_evals=250)",
            "seed": seed,
            "n_profiles": len(sub_idx),
            "vs_exact_feat43_top4_change_rate": vs_exact_43["top4_set_change_rate"],
            "vs_exact_feat43_mean_jaccard": vs_exact_43["mean_jaccard"],
            "vs_exact_concept14_top4_change_rate": vs_exact_14["top4_set_change_rate"],
            "vs_exact_concept14_mean_jaccard": vs_exact_14["mean_jaccard"],
        })

    # Across the 5 stochastic reruns on the EXACT same model & background, how many profiles change top-4?
    rerun_diff_43 = sum(
        len({frozenset(int(x) for x in perm_top4_43[s][i]) for s in range(5)}) > 1
        for i in range(len(sub_idx))
    ) / len(sub_idx)
    rerun_top1_43 = sum(
        len({int(perm_top4_43[s][i, 0]) for s in range(5)}) > 1
        for i in range(len(sub_idx))
    ) / len(sub_idx)
    rerun_diff_14 = sum(
        len({frozenset(int(x) for x in perm_top4_14[s][i]) for s in range(5)}) > 1
        for i in range(len(sub_idx))
    ) / len(sub_idx)
    pd.DataFrame(rerun_rows).to_csv(RESULTS_DIR / "e4_rq2_rerun_variance.csv", index=False)

    # =========================================================================
    # Task B4 (E4 Part 2): Stealthily Biased Background Attack (Laberge et al.)
    # =========================================================================
    print("=== Task B4 (E4 Part 2): Stealthily Biased Background Attack (Laberge et al., ICLR 2023) ===", flush=True)
    # Stratified real training pool of B=300 real profiles
    rng_pool = np.random.default_rng(2338)
    idx_g = rng_pool.choice(np.flatnonzero(y_train == 0), size=140, replace=False)
    idx_b = rng_pool.choice(np.flatnonzero(y_train == 1), size=160, replace=False)
    pool_idx = np.sort(np.concatenate([idx_g, idx_b]))
    X_pool = X_train.iloc[pool_idx].reset_index(drop=True)
    B = len(X_pool)

    # Precompute exact single-background-point interventional SHAP tensor T_test (750, 300, 43) and T_val (n_val_denied, 300, 43)
    T_test = np.empty((n_denied, B, len(features)), dtype=np.float32)
    T_val = np.empty((len(X_val_denied), B, len(features)), dtype=np.float32)
    for b in range(B):
        bg_one = X_pool.iloc[b : b + 1]
        expl_b = shap.TreeExplainer(xgb_model, data=bg_one, feature_perturbation="interventional", model_output="raw")
        T_test[:, b, :] = np.asarray(expl_b.shap_values(X_denied, check_additivity=False), dtype=np.float32)
        T_val[:, b, :] = np.asarray(expl_b.shap_values(X_val_denied, check_additivity=False), dtype=np.float32)

    # Verify exact linearity identity: mean_b T_test[:, b, :] == TreeExplainer(data=X_pool).shap_values(X_denied)
    direct_pool_shap = xgb_interventional_shap(xgb_model, X_denied, X_pool)
    linearity_err = float(np.max(np.abs(T_test.mean(axis=1) - direct_pool_shap)))
    print(f"  Verified interventional SHAP background-linearity max error: {linearity_err:.2e}", flush=True)
    if linearity_err > 1e-4:
        raise ValueError(f"Linearity check failed: {linearity_err}")

    # Baseline under uniform real-train pool distribution u = 1/B
    phi_u_test = T_test.mean(axis=1)
    top4_u_43 = topk_indices(phi_u_test, features, TOP_K)

    # Identify top-3 most frequently cited IMMUTABLE binary features in top-4 on denied test profiles
    immut_freq = {f_idx: int(sum(f_idx in row for row in top4_u_43)) for f_idx in immutable_43}
    top_immut_targets = sorted(immut_freq.keys(), key=lambda f: -immut_freq[f])[:4]

    # Also evaluate the grouped immutable concept 'ExternalRiskEstimate' (14-concept level)
    T_test_c = aggregate_to_concepts(T_test, feat_to_concept, C).astype(np.float32)
    T_val_c = aggregate_to_concepts(T_val, feat_to_concept, C).astype(np.float32)
    phi_u_test_c = T_test_c.mean(axis=1)
    top4_u_14 = topk_indices(phi_u_test_c, concept_names, TOP_K)
    ext_concept_idx = concept_names.index("ExternalRiskEstimate")

    attack_rows = []

    def run_target_attack(
        granularity: str,
        target_idx: int,
        target_name: str,
        T_te: np.ndarray,
        T_va: np.ndarray,
        phi_u: np.ndarray,
        top4_u: np.ndarray,
        names: list[str],
    ) -> None:
        affected = [i for i in range(len(phi_u)) if target_idx in set(int(x) for x in top4_u[i])]
        n_aff = len(affected)
        if n_aff == 0:
            return
        # Precompute validation average contribution vector for global pre-committed attacker
        val_mean_t = T_va[:, :, target_idx].mean(axis=0)  # (B,)
        # Also compute validation average gap to top-4 non-target features
        val_u = T_va.mean(axis=1)
        val_runner_gap = np.zeros(B, dtype=float)
        for v_i in range(len(val_u)):
            others = [j for j in np.argsort(-val_u[v_i]) if j != target_idx][:TOP_K]
            val_runner_gap += T_va[v_i, :, target_idx] - T_va[v_i, :, others].mean(axis=0)
        val_runner_gap /= max(len(val_u), 1)

        for delta in TV_BUDGETS:
            # --- Scenario A: Per-applicant post-hoc biased background (UNCOMMITTED) ---
            per_app_success = 0
            for i in affected:
                S_x = T_te[i]  # (B, D)
                # Fast check 1: exact TV-ball minimizer of phi_target(x; w)
                w1 = minimize_linear_over_tv_ball(S_x[:, target_idx], delta)
                if is_displaced(w1 @ S_x, target_idx, names, TOP_K):
                    per_app_success += 1
                    continue
                # Fast check 2: exact TV-ball minimizer of (phi_target - mean(top-4 runner-ups))
                runner_ups = [int(j) for j in np.argsort(-phi_u[i]) if int(j) != target_idx][:TOP_K]
                gap_vec = S_x[:, target_idx] - S_x[:, runner_ups].mean(axis=1)
                w2 = minimize_linear_over_tv_ball(gap_vec, delta)
                if is_displaced(w2 @ S_x, target_idx, names, TOP_K):
                    per_app_success += 1
                    continue
                # Exact LP check 3: minimax gap against top-4 runner-ups
                w3 = solve_tv_displacement_lp(S_x, target_idx, runner_ups, delta)
                if w3 is not None and is_displaced(w3 @ S_x, target_idx, names, TOP_K):
                    per_app_success += 1
                    continue

            # --- Scenario B: Single global biased background locked BEFORE scoring (PRE-COMMITTED RQ3) ---
            w_glob_1 = minimize_linear_over_tv_ball(val_mean_t, delta)
            w_glob_2 = minimize_linear_over_tv_ball(val_runner_gap, delta)
            # Attacker selects whichever of the two global candidates works better on validation
            val_disp_1 = sum(is_displaced(w_glob_1 @ T_va[v_i], target_idx, names, TOP_K) for v_i in range(len(T_va)))
            val_disp_2 = sum(is_displaced(w_glob_2 @ T_va[v_i], target_idx, names, TOP_K) for v_i in range(len(T_va)))
            w_glob = w_glob_2 if val_disp_2 >= val_disp_1 else w_glob_1
            tv_actual = float(0.5 * np.abs(w_glob - 1.0 / B).sum())

            global_success = sum(
                is_displaced(w_glob @ T_te[i], target_idx, names, TOP_K) for i in affected
            )

            rate_per = per_app_success / n_aff
            rate_glob = global_success / n_aff
            reduction_abs = rate_per - rate_glob
            reduction_rel = (reduction_abs / rate_per) if rate_per > 0 else 0.0

            attack_rows.append({
                "granularity": granularity,
                "target_feature": target_name,
                "tv_budget_delta": delta,
                "actual_global_tv": round(tv_actual, 4),
                "n_affected_denied": n_aff,
                "per_applicant_displaced": per_app_success,
                "per_applicant_success_rate": round(rate_per, 4),
                "global_precommitted_displaced": global_success,
                "global_precommitted_success_rate": round(rate_glob, 4),
                "precommitment_abs_reduction": round(reduction_abs, 4),
                "precommitment_rel_reduction": round(reduction_rel, 4),
            })

    for t_idx in top_immut_targets:
        run_target_attack("features_43", t_idx, features[t_idx], T_test, T_val, phi_u_test, top4_u_43, features)
    run_target_attack("concepts_14", ext_concept_idx, "ExternalRiskEstimate", T_test_c, T_val_c, phi_u_test_c, top4_u_14, concept_names)

    attack_df = pd.DataFrame(attack_rows)
    attack_df.to_csv(RESULTS_DIR / "e4_rq2_biased_background.csv", index=False)

    # Aggregate natural sensitivity by strategy
    strat_summary = (
        bg_df.groupby("strategy", sort=False)
        .agg(
            n_runs=("seed", "count"),
            feat43_top4_change_mean=("feat43_top4_change_rate", "mean"),
            feat43_top1_change_mean=("feat43_top1_change_rate", "mean"),
            feat43_jaccard_mean=("feat43_mean_jaccard", "mean"),
            concept14_top4_change_mean=("concept14_top4_change_rate", "mean"),
            concept14_jaccard_mean=("concept14_mean_jaccard", "mean"),
            immutable_share_mean=("mean_immutable_share_top4", "mean"),
        )
        .round(4)
        .reset_index()
        .to_dict(orient="records")
    )

    summary = {
        "experiment": "Task_B3_B4_E4_RQ2_Background_Sensitivity_And_Biased_Sampling",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
        "git_commit": get_git_commit(),
        "config_sha256": file_sha256(ROOT / "config.yaml"),
        "model": "XGB_locked_anchor (heloc_standard_v1/models/XGB.joblib)",
        "n_denied_test": n_denied,
        "background_linearity_max_error": linearity_err,
        "natural_background_sensitivity_by_strategy": strat_summary,
        "stochastic_rerun_multiplicity_hwang2026": {
            "explainer": "PermutationExplainer(max_evals=250)",
            "n_seeds": 5,
            "n_denied_profiles_tested": len(sub_idx),
            "feat43_any_top4_change_across_5_reruns": round(rerun_diff_43, 4),
            "feat43_any_top1_change_across_5_reruns": round(rerun_top1_43, 4),
            "concept14_any_top4_change_across_5_reruns": round(rerun_diff_14, 4),
        },
        "top_immutable_targets_tested": [
            {"feature": features[idx], "n_denied_with_feature_in_ref_top4": immut_freq[idx]}
            for idx in top_immut_targets
        ],
        "biased_background_attack_results": attack_rows,
    }
    (RESULTS_DIR / "e4_rq2_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"E4/RQ2 complete in {summary['elapsed_seconds']}s!", flush=True)
    print("\n--- Natural Background Sensitivity (mean across seeds) ---", flush=True)
    for row in strat_summary:
        print(
            f"  {row['strategy']:20s}: 43-feat top4-chg={row['feat43_top4_change_mean']:.1%}, "
            f"#1-chg={row['feat43_top1_change_mean']:.1%}, Jacc={row['feat43_jaccard_mean']:.3f} | "
            f"14-concept top4-chg={row['concept14_top4_change_mean']:.1%} | immut={row['immutable_share_mean']:.1%}",
            flush=True,
        )
    print(
        f"\n--- Stochastic SHAP Rerun Variance (5 seeds, n=100): 43-feat top4-chg={rerun_diff_43:.1%}, #1-chg={rerun_top1_43:.1%}, 14-concept top4-chg={rerun_diff_14:.1%} ---",
        flush=True,
    )
    print("\n--- Stealthily Biased Background Attack (delta=0.20 and delta=0.50) ---", flush=True)
    for r in attack_rows:
        if r["tv_budget_delta"] in (0.10, 0.20, 0.50):
            print(
                f"  [{r['granularity']}] {r['target_feature']:30s} delta={r['tv_budget_delta']:.2f} (n={r['n_affected_denied']}): "
                f"per-applicant={r['per_applicant_success_rate']:.1%} vs pre-committed-global={r['global_precommitted_success_rate']:.1%} "
                f"(reduction={r['precommitment_abs_reduction']:+.1%})",
                flush=True,
            )


if __name__ == "__main__":
    main()
