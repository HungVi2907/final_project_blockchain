"""Task C2 (E5 / RQ3) — Quantify Threat-Model Reduction under On-Chain Pre-Commitment
and run Background Distribution Audit (TV, ESS, KS, standardized mean-shift z) on
the globally biased background weights w_glob.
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
import shap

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


def is_displaced(phi: np.ndarray, target: int, item_names: list[str], k: int = TOP_K) -> bool:
    top_k = topk_indices(phi.reshape(1, -1), item_names, k)[0]
    return int(target) not in set(int(x) for x in top_k)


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


def weighted_ks_1d(x: np.ndarray, w_a: np.ndarray, x_ref: np.ndarray) -> float:
    """Weighted 1D Kolmogorov-Smirnov statistic between weighted sample (x, w_a) and unweighted x_ref."""
    vals = np.unique(np.concatenate([x, x_ref]))
    # Sort x and x_ref
    ox = np.argsort(x)
    sx, sw = x[ox], w_a[ox]
    cdf_a = np.cumsum(sw)[np.searchsorted(sx, vals, side="right") - 1]
    cdf_a = np.where(vals < sx[0], 0.0, cdf_a)

    sref = np.sort(x_ref)
    cdf_ref = np.searchsorted(sref, vals, side="right") / float(len(sref))
    return float(np.max(np.abs(cdf_a - cdf_ref)))


def build_threat_reduction_table() -> list[dict]:
    e3 = json.loads((RESULTS_DIR / "e3_rq1_summary.json").read_text(encoding="utf-8"))
    atk_df = pd.read_csv(RESULTS_DIR / "e4_rq2_biased_background.csv")

    rows = []
    # Scenario 1: Post-hoc model switching across Rashomon set R(epsilon) (RQ1)
    for eps_key in ("0.005", "0.01", "0.02"):
        blk = e3["results_by_epsilon"][eps_key]
        f43 = blk["features_43_k4"]["denied_by_at_least_one"]
        c14 = blk["concepts_14_k4"]["denied_by_at_least_one"]
        rows.append({
            "threat_scenario": "post_hoc_model_switching_RQ1",
            "scope_or_target": f"R(eps={eps_key}, n_models={blk['n_models']})_43features",
            "budget_or_epsilon": float(eps_key),
            "uncommitted_metric_name": "top4_disagreement_rate / mean_reasons / immut_drop_rate",
            "uncommitted_value": f43["any_topk_set_disagreement_rate"],
            "uncommitted_secondary": f"mean_reasons={f43['distinct_reasons_union_mean']};immut_drop={f43['immutable_shopping_shift']['can_drop_at_least_one_anchor_immutable_rate']}",
            "precommitted_value": 0.0,
            "precommitted_secondary": "mean_reasons=4.0000(fixed_1_set);immut_drop=0.0000",
            "abs_reduction": f43["any_topk_set_disagreement_rate"],
            "rel_reduction": 1.0,
            "blocked_status": "100% blocked after h_cfg anchored",
        })
        rows.append({
            "threat_scenario": "post_hoc_model_switching_RQ1",
            "scope_or_target": f"R(eps={eps_key}, n_models={blk['n_models']})_14concepts",
            "budget_or_epsilon": float(eps_key),
            "uncommitted_metric_name": "top4_disagreement_rate / mean_reasons",
            "uncommitted_value": c14["any_topk_set_disagreement_rate"],
            "uncommitted_secondary": f"mean_reasons={c14['distinct_reasons_union_mean']}",
            "precommitted_value": 0.0,
            "precommitted_secondary": "mean_reasons=4.0000(fixed_1_set)",
            "abs_reduction": c14["any_topk_set_disagreement_rate"],
            "rel_reduction": 1.0,
            "blocked_status": "100% blocked after h_cfg anchored",
        })

    # Scenario 2: Post-hoc background shopping vs. pre-committed single global background (RQ2)
    for _, r in atk_df.iterrows():
        rows.append({
            "threat_scenario": "post_hoc_background_shopping_RQ2",
            "scope_or_target": f"{r['granularity']}:{r['target_feature']}",
            "budget_or_epsilon": float(r["tv_budget_delta"]),
            "uncommitted_metric_name": "displacement_success_rate",
            "uncommitted_value": float(r["per_applicant_success_rate"]),
            "uncommitted_secondary": f"n_affected={int(r['n_affected_denied'])};displaced={int(r['per_applicant_displaced'])}",
            "precommitted_value": float(r["global_precommitted_success_rate"]),
            "precommitted_secondary": f"displaced={int(r['global_precommitted_displaced'])}",
            "abs_reduction": float(r["precommitment_abs_reduction"]),
            "rel_reduction": float(r["precommitment_rel_reduction"]),
            "blocked_status": "per_applicant_blocked;global_shift_auditable_via_h_cfg",
        })

    # Scenario 3: Post-hoc record/explanation tampering (Sanity check from T1-02)
    rows.append({
        "threat_scenario": "post_hoc_record_tampering_sanity_check",
        "scope_or_target": "T1-02_paired_modification (n=200 altered, n=200 original)",
        "budget_or_epsilon": 0.0,
        "uncommitted_metric_name": "tamper_detection_rate_editable_B0_B1",
        "uncommitted_value": 0.0,
        "uncommitted_secondary": "false_alerts=0/200",
        "precommitted_value": 1.0,
        "precommitted_secondary": "detected=200/200;false_alerts=0/200",
        "abs_reduction": 1.0,
        "rel_reduction": 1.0,
        "blocked_status": "100% detected via on-chain commitment / Merkle proof",
    })
    return rows


def run_background_audit() -> list[dict]:
    warnings.filterwarnings("ignore")
    _install_shap_xgb_compat()

    man = json.loads((HELOC_DIR / "manifest.json").read_text(encoding="utf-8"))
    features: list[str] = man["feature_order"]
    threshold = float(man["selected_threshold"])

    feat_df = pd.read_csv(ROOT / "data/cards/heloc_features.csv")
    concept_names = sorted(feat_df["raw_source_column"].unique().tolist())
    concept_to_idx = {c: idx for idx, c in enumerate(concept_names)}
    feat_to_concept = [concept_to_idx[str(feat_df.loc[feat_df["feature_name"] == f, "raw_source_column"].iloc[0])] for f in features]
    C = len(concept_names)

    train_df = pd.read_csv(HELOC_DIR / "data/train.csv")
    val_df = pd.read_csv(HELOC_DIR / "data/validation.csv")
    X_train, y_train = train_df[features], train_df["label"].to_numpy(dtype=int)
    X_val = val_df[features]

    xgb_model = joblib.load(HELOC_DIR / "models/XGB.joblib")
    p_val = xgb_model.predict_proba(X_val)[:, 1]
    X_val_denied = X_val[p_val >= threshold].reset_index(drop=True)

    # Exact same B=300 real training pool used in Task B4 (run_e4_rq2.py)
    rng_pool = np.random.default_rng(2338)
    idx_g = rng_pool.choice(np.flatnonzero(y_train == 0), size=140, replace=False)
    idx_b = rng_pool.choice(np.flatnonzero(y_train == 1), size=160, replace=False)
    pool_idx = np.sort(np.concatenate([idx_g, idx_b]))
    X_pool = X_train.iloc[pool_idx].reset_index(drop=True)
    B = len(X_pool)

    T_val = np.empty((len(X_val_denied), B, len(features)), dtype=np.float32)
    for b in range(B):
        expl_b = shap.TreeExplainer(xgb_model, data=X_pool.iloc[b : b + 1], feature_perturbation="interventional", model_output="raw")
        T_val[:, b, :] = np.asarray(expl_b.shap_values(X_val_denied, check_additivity=False), dtype=np.float32)

    T_val_c = np.zeros((len(X_val_denied), B, C), dtype=np.float32)
    for f_idx, c_idx in enumerate(feat_to_concept):
        T_val_c[:, :, c_idx] += T_val[:, :, f_idx]

    X_train_np = X_train.to_numpy(dtype=float)
    X_pool_np = X_pool.to_numpy(dtype=float)
    train_means = X_train_np.mean(axis=0)
    train_stds = np.where(X_train_np.std(axis=0) > 1e-12, X_train_np.std(axis=0), 1.0)
    pool_means = X_pool_np.mean(axis=0)

    targets = [
        ("features_43", features.index("ExternalRiskEstimate_geq_80"), "ExternalRiskEstimate_geq_80", T_val, features),
        ("features_43", features.index("NoDelqEver"), "NoDelqEver", T_val, features),
        ("features_43", features.index("ExternalRiskEstimate_geq_70"), "ExternalRiskEstimate_geq_70", T_val, features),
        ("concepts_14", concept_names.index("ExternalRiskEstimate"), "ExternalRiskEstimate", T_val_c, concept_names),
    ]

    audit_rows = []
    for gran, t_idx, t_name, T_va, names in targets:
        val_mean_t = T_va[:, :, t_idx].mean(axis=0)
        val_u = T_va.mean(axis=1)
        val_runner_gap = np.zeros(B, dtype=float)
        for v_i in range(len(val_u)):
            others = [j for j in np.argsort(-val_u[v_i]) if j != t_idx][:TOP_K]
            val_runner_gap += T_va[v_i, :, t_idx] - T_va[v_i, :, others].mean(axis=0)
        val_runner_gap /= max(len(val_u), 1)

        for delta in TV_BUDGETS:
            w1 = minimize_linear_over_tv_ball(val_mean_t, delta)
            w2 = minimize_linear_over_tv_ball(val_runner_gap, delta)
            d1 = sum(is_displaced(w1 @ T_va[v_i], t_idx, names, TOP_K) for v_i in range(len(T_va)))
            d2 = sum(is_displaced(w2 @ T_va[v_i], t_idx, names, TOP_K) for v_i in range(len(T_va)))
            w = w2 if d2 >= d1 else w1

            tv_actual = float(0.5 * np.abs(w - 1.0 / B).sum())
            ess = float(1.0 / np.sum(w ** 2))
            ess_ratio = ess / float(B)
            w_means = w @ X_pool_np
            mean_shifts_abs = np.abs(w_means - train_means)
            z_shifts = mean_shifts_abs / train_stds
            max_z = float(np.max(z_shifts))
            max_z_feat = features[int(np.argmax(z_shifts))]
            ks_stats = [weighted_ks_1d(X_pool_np[:, j], w, X_train_np[:, j]) for j in range(len(features))]
            max_ks = float(np.max(ks_stats))
            max_ks_feat = features[int(np.argmax(ks_stats))]
            tgt_z = float(z_shifts[features.index(t_name)]) if t_name in features else float(z_shifts[features.index("ExternalRiskEstimate_geq_70")])

            audit_rows.append({
                "granularity": gran,
                "target_feature": t_name,
                "tv_budget_delta": float(delta),
                "actual_tv_distance": round(tv_actual, 4),
                "pool_size_B": B,
                "effective_sample_size_ess": round(ess, 2),
                "ess_ratio": round(ess_ratio, 4),
                "max_feature_mean_shift_abs": round(float(np.max(mean_shifts_abs)), 4),
                "max_standardized_mean_shift_z": round(max_z, 4),
                "max_z_feature": max_z_feat,
                "max_weighted_ks_stat": round(max_ks, 4),
                "max_ks_feature": max_ks_feat,
                "target_mean_shift_z": round(tgt_z, 4),
                "auditor_flagged_ess_lt_080": bool(ess_ratio < 0.80),
                "auditor_flagged_z_gt_025": bool(max_z > 0.25),
                "auditor_flagged_either": bool(ess_ratio < 0.80 or max_z > 0.25),
            })
    return audit_rows


def main() -> None:
    t0 = time.perf_counter()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    threat_rows = build_threat_reduction_table()
    audit_rows = run_background_audit()

    threat_df = pd.DataFrame(threat_rows)
    audit_df = pd.DataFrame(audit_rows)
    threat_df.to_csv(RESULTS_DIR / "e5_rq3_threat_reduction.csv", index=False)
    audit_df.to_csv(RESULTS_DIR / "e5_rq3_bg_audit.csv", index=False)

    # Summarize detection thresholds
    flagged_by_delta = (
        audit_df.groupby("tv_budget_delta")
        .agg(
            mean_ess_ratio=("ess_ratio", "mean"),
            mean_max_z=("max_standardized_mean_shift_z", "mean"),
            mean_max_ks=("max_weighted_ks_stat", "mean"),
            flagged_rate=("auditor_flagged_either", "mean"),
        )
        .round(4)
        .reset_index()
        .to_dict(orient="records")
    )

    summary = {
        "experiment": "Task_C2_E5_RQ3_Threat_Reduction_And_Background_Audit",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
        "git_commit": get_git_commit(),
        "config_sha256": file_sha256(ROOT / "config.yaml"),
        "threat_reduction_count": len(threat_rows),
        "background_audit_count": len(audit_rows),
        "background_audit_by_delta": flagged_by_delta,
        "threat_reduction_rows": threat_rows,
        "background_audit_rows": audit_rows,
    }
    (RESULTS_DIR / "e5_rq3_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"E5/RQ3 threat & background audit complete in {summary['elapsed_seconds']}s!", flush=True)
    print("\n--- Background Audit Detectability by TV Budget delta ---", flush=True)
    for row in flagged_by_delta:
        print(
            f"  delta={row['tv_budget_delta']:.2f}: ESS_ratio={row['mean_ess_ratio']:.3f}, "
            f"max_z={row['mean_max_z']:.3f}, max_KS={row['mean_max_ks']:.3f}, flagged_rate={row['flagged_rate']:.1%}",
            flush=True,
        )


if __name__ == "__main__":
    main()
