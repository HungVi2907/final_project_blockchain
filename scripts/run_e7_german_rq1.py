"""Task C4 (E7) — Secondary Dataset Generalization Check of RQ1 on Statlog German Credit
(UCI ID 144, n=1,000, 20 raw attributes).

Builds an empirical Rashomon set across LR, RF, and XGBoost on the 640/160/200 split,
computes exact interventional SHAP on a fixed 100-row training background, verifies 100%
additivity, and measures top-4 denial-reason disagreement at BOTH encoded-feature level
and the 20 raw UCI attribute level.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time
import warnings

import numpy as np
import pandas as pd
import shap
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
RESULTS_DIR = ROOT / "results"
GERMAN_DATA = ROOT / "data" / "raw" / "german_uci144" / "german.data"

SEED = 2338
TOP_K = 4
EPSILONS = (0.01, 0.02)

GERMAN_UCI144_COLUMNS = [
    "checking_status",
    "duration_months",
    "credit_history",
    "purpose",
    "credit_amount",
    "savings_status",
    "employment_since",
    "installment_rate",
    "personal_status_sex",
    "other_debtors",
    "residence_since",
    "property_magnitude",
    "age_years",
    "other_payment_plans",
    "housing",
    "existing_credits",
    "job",
    "liable_persons",
    "own_telephone",
    "foreign_worker",
    "class_raw",
]
GERMAN_RAW_ATTRS = GERMAN_UCI144_COLUMNS[:-1]
GERMAN_NUM_COLS = [
    "duration_months",
    "credit_amount",
    "installment_rate",
    "residence_since",
    "age_years",
    "existing_credits",
    "liable_persons",
]
GERMAN_CAT_COLS = [c for c in GERMAN_RAW_ATTRS if c not in GERMAN_NUM_COLS]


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


def analyze_disagreement(
    topk_idx: np.ndarray,  # (M, N, k)
    families: list[str],
    mask: np.ndarray,
    k: int = TOP_K,
) -> tuple[dict, list[dict]]:
    M = topk_idx.shape[0]
    sel = np.flatnonzero(mask)
    n_sel = len(sel)

    any_set_diff = 0
    any_top1_diff = 0
    union_sizes = []
    for i in sel:
        sets_i = [frozenset(int(x) for x in topk_idx[m, i]) for m in range(M)]
        top1_i = {int(topk_idx[m, i, 0]) for m in range(M)}
        if len(set(sets_i)) > 1:
            any_set_diff += 1
        if len(top1_i) > 1:
            any_top1_diff += 1
        union_sizes.append(len(set().union(*sets_i)))

    pair_groups: dict[str, list[float]] = {}
    all_j = []
    for m1 in range(M):
        for m2 in range(m1 + 1, M):
            j_vals = []
            for i in sel:
                s1 = set(int(x) for x in topk_idx[m1, i])
                s2 = set(int(x) for x in topk_idx[m2, i])
                inter = len(s1 & s2)
                j_vals.append(inter / (2 * k - inter))
            mj = float(np.mean(j_vals))
            all_j.append(mj)
            gkey = "_vs_".join(sorted((families[m1], families[m2])))
            pair_groups.setdefault(gkey, []).append(mj)

    within_j = []
    cross_j = []
    pw_rows = []
    for gkey, vals in sorted(pair_groups.items()):
        f1, f2 = gkey.split("_vs_")
        is_w = (f1 == f2)
        if is_w:
            within_j.extend(vals)
        else:
            cross_j.extend(vals)
        pw_rows.append({
            "pair_group": gkey,
            "relation": "within_family" if is_w else "cross_family",
            "n_pairs": len(vals),
            "mean_jaccard": round(float(np.mean(vals)), 4),
        })

    summary = {
        "n_profiles": int(n_sel),
        "n_models": int(M),
        "any_top4_set_disagreement_rate": round(any_set_diff / max(n_sel, 1), 4),
        "any_top1_disagreement_rate": round(any_top1_diff / max(n_sel, 1), 4),
        "distinct_reasons_union_mean": round(float(np.mean(union_sizes)), 4) if union_sizes else 0.0,
        "distinct_reasons_union_max": int(max(union_sizes)) if union_sizes else 0,
        "mean_pairwise_jaccard_all": round(float(np.mean(all_j)), 4) if all_j else 1.0,
        "mean_pairwise_jaccard_within_family": round(float(np.mean(within_j)), 4) if within_j else None,
        "mean_pairwise_jaccard_cross_family": round(float(np.mean(cross_j)), 4) if cross_j else None,
    }
    return summary, pw_rows


def main() -> None:
    warnings.filterwarnings("ignore")
    _install_shap_xgb_compat()
    t0 = time.perf_counter()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(GERMAN_DATA, sep=r"\s+", header=None, names=GERMAN_UCI144_COLUMNS)
    X = df[GERMAN_RAW_ATTRS].copy()
    y = (df["class_raw"].to_numpy() == 2).astype(int)  # 1 = Bad, 0 = Good

    X_tv, X_te, y_tv, y_te = train_test_split(X, y, test_size=0.20, stratify=y, random_state=SEED)
    X_tr, X_va, y_tr, y_va = train_test_split(X_tv, y_tv, test_size=0.20, stratify=y_tv, random_state=SEED)

    # Fit shared unscaled+one-hot preprocessor strictly on training rows (640 rows);
    # LR scales inside its own Pipeline so tree split thresholds stay exact (no float rounding).
    prep = ColumnTransformer(
        transformers=[
            ("num", SimpleImputer(strategy="median"), GERMAN_NUM_COLS),
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), GERMAN_CAT_COLS),
        ],
        remainder="drop",
    )
    X_tr_enc = prep.fit_transform(X_tr)
    X_va_enc = prep.transform(X_va)
    X_te_enc = prep.transform(X_te)

    # Build clean encoded feature names and exact mapping back to the 20 raw UCI attributes
    enc_names = list(GERMAN_NUM_COLS)
    raw_attr_of_enc = list(GERMAN_NUM_COLS)
    ohe = prep.named_transformers_["cat"]
    for col_name, cats in zip(GERMAN_CAT_COLS, ohe.categories_):
        for cat in cats:
            enc_names.append(f"{col_name}={cat}")
            raw_attr_of_enc.append(col_name)

    raw_to_idx = {name: i for i, name in enumerate(GERMAN_RAW_ATTRS)}
    enc_to_raw_idx = [raw_to_idx[r] for r in raw_attr_of_enc]

    X_tr_df = pd.DataFrame(X_tr_enc, columns=enc_names)
    X_va_df = pd.DataFrame(X_va_enc, columns=enc_names)
    X_te_df = pd.DataFrame(X_te_enc, columns=enc_names)

    rng_bg = np.random.default_rng(SEED)
    bg_idx = rng_bg.choice(len(X_tr_df), size=100, replace=False)
    X_bg_df = X_tr_df.iloc[bg_idx].reset_index(drop=True)

    # Build compact multi-family candidate pool (~45 models)
    candidates = []
    for c_val in (0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0):
        candidates.append((
            f"LR_l2_C{str(c_val).replace('.', 'p')}",
            "LR",
            Pipeline([("scale", StandardScaler()), ("model", LogisticRegression(C=c_val, max_iter=3000, random_state=SEED))]),
        ))
    for c_val in (0.05, 0.1, 0.25, 0.5, 1.0):
        candidates.append((
            f"LR_l1_C{str(c_val).replace('.', 'p')}",
            "LR",
            Pipeline([("scale", StandardScaler()), ("model", LogisticRegression(C=c_val, penalty="l1", solver="saga", max_iter=5000, random_state=SEED))]),
        ))
    for depth in (5, 8, 12, None):
        for leaf in (2, 4, 8):
            for s in (2338, 2339):
                d_str = "none" if depth is None else str(depth)
                candidates.append((f"RF_d{d_str}_l{leaf}_s{s}", "RF", RandomForestClassifier(n_estimators=250, max_depth=depth, min_samples_leaf=leaf, random_state=s, n_jobs=-1)))
    for depth in (2, 3, 4):
        for lr in (0.03, 0.05, 0.1):
            for n_est in (100, 200):
                for s in (2338, 2339):
                    candidates.append((
                        f"XGB_d{depth}_lr{str(lr).replace('.', 'p')}_n{n_est}_s{s}",
                        "XGBoost",
                        XGBClassifier(max_depth=depth, learning_rate=lr, n_estimators=n_est, subsample=0.85, colsample_bytree=0.85, random_state=s, n_jobs=-1, tree_method="hist", eval_metric="logloss"),
                    ))

    fitted = []
    for mid, fam, clf in candidates:
        clf.fit(X_tr_df, y_tr)
        val_p = clf.predict_proba(X_va_df)[:, 1]
        te_p = clf.predict_proba(X_te_df)[:, 1]
        thr = choose_threshold_f1(y_va, val_p)
        fitted.append({
            "model_id": mid,
            "family": fam,
            "clf": clf,
            "threshold": thr,
            "val_ap": float(average_precision_score(y_va, val_p)),
            "val_auc": float(roc_auc_score(y_va, val_p)),
            "test_ap": float(average_precision_score(y_te, te_p)),
            "test_auc": float(roc_auc_score(y_te, te_p)),
            "test_pred": (te_p >= thr).astype(int),
            "test_prob": te_p,
        })

    best_val_ap = max(m["val_ap"] for m in fitted)
    r020 = [m for m in fitted if m["val_ap"] >= best_val_ap - 0.02 - 1e-12]

    # Compute exact interventional SHAP on the fixed 100-row background for all R(0.02) models
    bg_masker = shap.maskers.Independent(X_bg_df, max_samples=len(X_bg_df))
    shap_enc_list = []
    max_res_by_fam = {"LR": 0.0, "RF": 0.0, "XGBoost": 0.0}
    for m in r020:
        clf = m["clf"]
        fam = m["family"]
        if fam == "LR":
            scaler = clf.named_steps["scale"]
            lr_model = clf.named_steps["model"]
            mu_bg = scaler.transform(X_bg_df).mean(axis=0)
            w = lr_model.coef_[0]
            b = float(lr_model.intercept_[0])
            base = b + float(mu_bg @ w)
            sv = (scaler.transform(X_te_df) - mu_bg) * w
            res = float(np.max(np.abs(base + sv.sum(axis=1) - clf.decision_function(X_te_df))))
        elif fam == "XGBoost":
            expl = shap.TreeExplainer(clf, data=bg_masker, feature_perturbation="interventional", model_output="raw")
            sv = np.asarray(expl.shap_values(X_te_df, check_additivity=False), dtype=float)
            base = float(np.asarray(expl.expected_value).reshape(-1)[0])
            res = float(np.max(np.abs(base + sv.sum(axis=1) - clf.predict(X_te_df, output_margin=True))))
        else:
            expl = shap.TreeExplainer(clf, data=bg_masker, feature_perturbation="interventional", model_output="probability")
            sv_raw = expl.shap_values(X_te_df, check_additivity=False)
            if isinstance(sv_raw, list):
                sv = np.asarray(sv_raw[1], dtype=float)
                base = float(np.asarray(expl.expected_value)[1])
            elif sv_raw.ndim == 3:
                sv = np.asarray(sv_raw[:, :, 1], dtype=float)
                base = float(np.asarray(expl.expected_value)[1])
            else:
                sv = np.asarray(sv_raw, dtype=float)
                base = float(expl.expected_value)
            res = float(np.max(np.abs(base + sv.sum(axis=1) - clf.predict_proba(X_te_df)[:, 1])))
        if res > 1e-4:
            raise ValueError(f"Additivity check failed for {m['model_id']}: {res}")
        max_res_by_fam[fam] = max(max_res_by_fam[fam], res)
        shap_enc_list.append(sv)

    shap_enc_all = np.stack(shap_enc_list, axis=0)  # (M, 200, D_enc)
    M_all, N_te, _ = shap_enc_all.shape
    shap_raw_all = np.zeros((M_all, N_te, len(GERMAN_RAW_ATTRS)), dtype=float)
    for f_i, r_i in enumerate(enc_to_raw_idx):
        shap_raw_all[:, :, r_i] += shap_enc_all[:, :, f_i]

    results_by_eps = {}
    pw_all_rows = []
    for eps in EPSILONS:
        idx_sub = [i for i, m in enumerate(r020) if m["val_ap"] >= best_val_ap - eps - 1e-12]
        sub_models = [r020[i] for i in idx_sub]
        sub_fams = [m["family"] for m in sub_models]
        dec_mat = np.vstack([m["test_pred"] for m in sub_models])
        denied_any = dec_mat.max(axis=0) == 1
        denied_all = dec_mat.min(axis=0) == 1
        amb_count = int((denied_any & (~denied_all)).sum())

        topk_enc = np.stack([topk_indices(shap_enc_all[i], enc_names, TOP_K) for i in idx_sub], axis=0)
        topk_raw = np.stack([topk_indices(shap_raw_all[i], GERMAN_RAW_ATTRS, TOP_K) for i in idx_sub], axis=0)

        s_enc, pw_enc = analyze_disagreement(topk_enc, sub_fams, denied_any, TOP_K)
        s_raw, pw_raw = analyze_disagreement(topk_raw, sub_fams, denied_any, TOP_K)
        s_raw_all, _ = analyze_disagreement(topk_raw, sub_fams, denied_all, TOP_K)

        for r in pw_enc:
            pw_all_rows.append({"epsilon": eps, "granularity": f"encoded_{len(enc_names)}", **r})
        for r in pw_raw:
            pw_all_rows.append({"epsilon": eps, "granularity": "raw_20_attrs", **r})

        results_by_eps[str(eps)] = {
            "epsilon": eps,
            "n_models": len(sub_models),
            "by_family": {fam: sub_fams.count(fam) for fam in ("LR", "RF", "XGBoost")},
            "val_ap_range": [round(min(m["val_ap"] for m in sub_models), 4), round(max(m["val_ap"] for m in sub_models), 4)],
            "test_ap_range": [round(min(m["test_ap"] for m in sub_models), 4), round(max(m["test_ap"] for m in sub_models), 4)],
            "test_auc_range": [round(min(m["test_auc"] for m in sub_models), 4), round(max(m["test_auc"] for m in sub_models), 4)],
            "predictive_multiplicity": {
                "denied_by_at_least_one": int(denied_any.sum()),
                "unanimously_denied": int(denied_all.sum()),
                "decision_ambiguity_count": amb_count,
                "decision_ambiguity_rate": round(amb_count / N_te, 4),
            },
            "encoded_features_k4": s_enc,
            "raw_20_attributes_k4_denied_any": s_raw,
            "raw_20_attributes_k4_unanimously_denied": s_raw_all,
        }

    pd.DataFrame(pw_all_rows).to_csv(RESULTS_DIR / "e7_german_rq1_pairwise.csv", index=False)

    summary = {
        "experiment": "Task_C4_E7_German_Credit_UCI144_RQ1_Generalization",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
        "git_commit": get_git_commit(),
        "dataset": "german_uci144 (data/raw/german_uci144/german.data)",
        "dataset_sha256": file_sha256(GERMAN_DATA),
        "split_counts": {"train": len(X_tr), "validation": len(X_va), "test": len(X_te)},
        "n_encoded_features": len(enc_names),
        "n_raw_attributes": len(GERMAN_RAW_ATTRS),
        "candidate_pool_size": len(fitted),
        "best_val_ap": round(best_val_ap, 6),
        "max_additivity_residual_by_family": max_res_by_fam,
        "all_passed_additivity_1e4": True,
        "results_by_epsilon": results_by_eps,
    }
    (RESULTS_DIR / "e7_german_rq1_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"E7 German Credit RQ1 complete in {summary['elapsed_seconds']}s!", flush=True)
    for eps_str, blk in results_by_eps.items():
        r20 = blk["raw_20_attributes_k4_denied_any"]
        print(
            f"  eps={eps_str} ({blk['n_models']} models {blk['by_family']}): "
            f"amb={blk['predictive_multiplicity']['decision_ambiguity_rate']:.1%} | "
            f"20-attr top4-diff={r20['any_top4_set_disagreement_rate']:.1%}, #1-diff={r20['any_top1_disagreement_rate']:.1%}, "
            f"Jacc(within={r20['mean_pairwise_jaccard_within_family']}, cross={r20['mean_pairwise_jaccard_cross_family']})",
            flush=True,
        )


if __name__ == "__main__":
    main()
