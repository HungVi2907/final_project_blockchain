"""Task B2 (E3 / RQ1) — Measure credit-denial explanation disagreement across the
deduplicated empirical Rashomon sets R(0.005), R(0.010), R(0.020) on FICO HELOC.

Includes all three reviewer-proofing refinements:
  1. Deduplicated Rashomon set (drops exact duplicate LR_l2_C0p01_s2338).
  2. Dual-granularity disagreement: 43 binary/numeric model features AND 14 raw
     credit-bureau concepts (summing thermometer-encoded SHAP attributions).
  3. Matched-denial-rate control alongside max-Validation-F1 thresholds.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
HELOC_DIR = ROOT / "artifacts" / "heloc_standard_v1"
SHAP_CACHE_DIR = ROOT / "artifacts" / "rashomon_shap"
MODELS_DIR = ROOT / "artifacts" / "rashomon_models"
RESULTS_DIR = ROOT / "results"

EPSILONS = (0.005, 0.01, 0.02)
K_VALUES = (3, 4, 5)
PRIMARY_K = 4


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def get_git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


def bootstrap_ci(values: np.ndarray, seed: int = 2338, repeats: int = 2000) -> list[float]:
    if len(values) == 0:
        return [0.0, 0.0]
    rng = np.random.default_rng(seed)
    n = len(values)
    idx = rng.integers(0, n, size=(repeats, n))
    means = values[idx].mean(axis=1)
    return [round(float(np.quantile(means, 0.025)), 4), round(float(np.quantile(means, 0.975)), 4)]


def compute_topk_indices(shap_tensor: np.ndarray, feature_names: list[str], k: int) -> np.ndarray:
    """Return (M, N, k) integer indices of top-k positive Bad-contributing features.
    Tie-breaker: ascending feature name (pre-indexed via stable lexsort).
    """
    M, N, D = shap_tensor.shape
    name_order = np.argsort(np.array(feature_names, dtype=object))
    inv_rank = np.empty(D, dtype=np.int32)
    inv_rank[name_order] = np.arange(D, dtype=np.int32)
    # Sort by (-shap_value, name_rank)
    out = np.empty((M, N, k), dtype=np.int16)
    for m in range(M):
        vals = shap_tensor[m]  # (N, D)
        for i in range(N):
            order = np.lexsort((inv_rank, -vals[i]))
            out[m, i] = order[:k]
    return out


def analyze_level(
    topk_idx: np.ndarray,  # (M, N, k)
    shap_tensor: np.ndarray,  # (M, N, D)
    item_names: list[str],
    families: list[str],
    mask_profiles: np.ndarray,  # (N,) bool
    anchor_idx: int | None,
    immutable_item_indices: set[int],
    k: int,
) -> tuple[dict, pd.DataFrame, list[dict]]:
    """Compute per-applicant disagreement, pairwise within/cross-family Jaccard & Spearman,
    and explanation shopping metrics on masked profiles."""
    M, N, D = shap_tensor.shape
    sel_indices = np.flatnonzero(mask_profiles)
    n_sel = len(sel_indices)

    any_set_diff = np.zeros(n_sel, dtype=float)
    any_top1_diff = np.zeros(n_sel, dtype=float)
    distinct_sets_cnt = np.zeros(n_sel, dtype=int)
    distinct_reasons_cnt = np.zeros(n_sel, dtype=int)
    distinct_top1_cnt = np.zeros(n_sel, dtype=int)
    immutable_min_cnt = np.zeros(n_sel, dtype=int)
    immutable_max_cnt = np.zeros(n_sel, dtype=int)
    anchor_has_immut = np.zeros(n_sel, dtype=bool)
    can_drop_any_anchor_immut = np.zeros(n_sel, dtype=bool)

    per_app_rows = []
    # Also track per-item suppression rate (for top frequent immutable features in anchor)
    anchor_item_present = np.zeros((n_sel, D), dtype=bool)
    other_can_drop_item = np.zeros((n_sel, D), dtype=bool)

    for pos, i in enumerate(sel_indices):
        sets_i = [frozenset(int(x) for x in topk_idx[m, i]) for m in range(M)]
        top1_i = [int(topk_idx[m, i, 0]) for m in range(M)]
        uniq_sets = set(sets_i)
        union_reasons = set().union(*sets_i)
        uniq_top1 = set(top1_i)

        any_set_diff[pos] = 1.0 if len(uniq_sets) > 1 else 0.0
        any_top1_diff[pos] = 1.0 if len(uniq_top1) > 1 else 0.0
        distinct_sets_cnt[pos] = len(uniq_sets)
        distinct_reasons_cnt[pos] = len(union_reasons)
        distinct_top1_cnt[pos] = len(uniq_top1)

        imm_counts = [sum(1 for f in s if f in immutable_item_indices) for s in sets_i]
        immutable_min_cnt[pos] = min(imm_counts)
        immutable_max_cnt[pos] = max(imm_counts)

        if anchor_idx is not None:
            a_set = sets_i[anchor_idx]
            a_immut = [f for f in a_set if f in immutable_item_indices]
            if a_immut:
                anchor_has_immut[pos] = True
                # Can at least one immutable feature from anchor's top-k be pushed out by another model in R(eps)?
                can_drop_any_anchor_immut[pos] = any(
                    any(f not in s for s in sets_i) for f in a_immut
                )
            for f in a_set:
                anchor_item_present[pos, f] = True
                if any(f not in s for s in sets_i):
                    other_can_drop_item[pos, f] = True

        per_app_rows.append({
            "test_index": int(i),
            "distinct_topk_sets": int(len(uniq_sets)),
            "distinct_reasons_union": int(len(union_reasons)),
            "distinct_top1_reasons": int(len(uniq_top1)),
            "any_topk_set_diff": int(len(uniq_sets) > 1),
            "any_top1_diff": int(len(uniq_top1) > 1),
            "min_immutable_in_topk": int(min(imm_counts)),
            "max_immutable_in_topk": int(max(imm_counts)),
        })

    # Fast vectorized pairwise Jaccard & overlap across all M*(M-1)/2 model pairs on selected profiles
    # Build binary indicator (M, n_sel, D)
    ind = np.zeros((M, n_sel, D), dtype=np.float32)
    for m in range(M):
        for pos, i in enumerate(sel_indices):
            ind[m, pos, topk_idx[m, i]] = 1.0

    # Pairwise intersections across selected profiles: shape (M, M, n_sel) via einsum
    # Reshape to (M, n_sel*D) is wrong; use loop over pairs (M<=106 => 5565 pairs, very fast with numpy!)
    pair_groups: dict[str, list[tuple[float, float, float]]] = {}
    all_jacc = []
    all_ov = []
    all_disagree = []

    # Precompute rank arrays for Spearman correlation on a stratified subsample of 200 selected profiles (fast & exact-precision)
    rng_sp = np.random.default_rng(2338)
    sp_sub = sel_indices if n_sel <= 200 else np.sort(rng_sp.choice(sel_indices, size=200, replace=False))
    ranks = np.empty((M, len(sp_sub), D), dtype=np.float32)
    for m in range(M):
        for j_idx, prof_i in enumerate(sp_sub):
            # Average rank via scipy/argsort
            order = np.argsort(shap_tensor[m, prof_i])
            r = np.empty(D, dtype=np.float32)
            r[order] = np.arange(D, dtype=np.float32)
            r -= r.mean()
            norm = np.linalg.norm(r)
            ranks[m, j_idx] = r / norm if norm > 0 else r

    pair_spearman_by_group: dict[str, list[float]] = {}
    for m1 in range(M):
        for m2 in range(m1 + 1, M):
            inter = np.sum(ind[m1] * ind[m2], axis=1)  # (n_sel,)
            jacc_vec = inter / (2.0 * k - inter)
            ov_vec = inter / float(k)
            dis_vec = (inter < k).astype(float)

            mj = float(jacc_vec.mean())
            mo = float(ov_vec.mean())
            md = float(dis_vec.mean())
            sp_val = float(np.sum(ranks[m1] * ranks[m2], axis=1).mean())

            all_jacc.append(mj)
            all_ov.append(mo)
            all_disagree.append(md)

            f1, f2 = sorted((families[m1], families[m2]))
            gkey = f"{f1}_vs_{f2}"
            pair_groups.setdefault(gkey, []).append((mj, mo, md))
            pair_spearman_by_group.setdefault(gkey, []).append(sp_val)

    pairwise_rows = []
    within_j, cross_j = [], []
    for gkey, vals in sorted(pair_groups.items()):
        arr = np.asarray(vals, dtype=float)
        sp_arr = np.asarray(pair_spearman_by_group[gkey], dtype=float)
        f1, f2 = gkey.split("_vs_")
        is_within = (f1 == f2)
        if is_within:
            within_j.extend(arr[:, 0].tolist())
        else:
            cross_j.extend(arr[:, 0].tolist())
        pairwise_rows.append({
            "pair_group": gkey,
            "relation": "within_family" if is_within else "cross_family",
            "n_model_pairs": int(len(vals)),
            "mean_jaccard": round(float(arr[:, 0].mean()), 4),
            "mean_topk_overlap": round(float(arr[:, 1].mean()), 4),
            "mean_topk_disagreement_rate": round(float(arr[:, 2].mean()), 4),
            "mean_spearman_rank_corr": round(float(sp_arr.mean()), 4),
        })

    # Per-feature suppression rates for top immutable items in anchor
    suppression_by_item = {}
    if anchor_idx is not None:
        item_counts = anchor_item_present.sum(axis=0)
        top_immut_items = sorted(
            [f for f in immutable_item_indices if item_counts[f] >= 20],
            key=lambda f: -item_counts[f],
        )[:6]
        for f in top_immut_items:
            pres = int(item_counts[f])
            dropped = int(other_can_drop_item[:, f].sum())
            suppression_by_item[item_names[f]] = {
                "present_in_anchor_topk": pres,
                "displaced_by_other_rashomon_model": dropped,
                "displacement_rate": round(dropped / pres, 4) if pres > 0 else 0.0,
            }

    summary = {
        "n_profiles": int(n_sel),
        "n_models": int(M),
        "k": int(k),
        "any_topk_set_disagreement_rate": round(float(any_set_diff.mean()), 4),
        "any_topk_set_disagreement_ci95": bootstrap_ci(any_set_diff),
        "any_top1_disagreement_rate": round(float(any_top1_diff.mean()), 4),
        "any_top1_disagreement_ci95": bootstrap_ci(any_top1_diff),
        "distinct_topk_sets_mean": round(float(distinct_sets_cnt.mean()), 4),
        "distinct_topk_sets_median": float(np.median(distinct_sets_cnt)),
        "distinct_topk_sets_max": int(distinct_sets_cnt.max()) if n_sel else 0,
        "distinct_reasons_union_mean": round(float(distinct_reasons_cnt.mean()), 4),
        "distinct_reasons_union_median": float(np.median(distinct_reasons_cnt)),
        "distinct_reasons_union_p90": float(np.quantile(distinct_reasons_cnt, 0.90)) if n_sel else 0.0,
        "distinct_reasons_union_max": int(distinct_reasons_cnt.max()) if n_sel else 0,
        "distinct_top1_reasons_mean": round(float(distinct_top1_cnt.mean()), 4),
        "distinct_top1_reasons_max": int(distinct_top1_cnt.max()) if n_sel else 0,
        "mean_pairwise_jaccard_all": round(float(np.mean(all_jacc)), 4) if all_jacc else 1.0,
        "mean_pairwise_jaccard_within_family": round(float(np.mean(within_j)), 4) if within_j else None,
        "mean_pairwise_jaccard_cross_family": round(float(np.mean(cross_j)), 4) if cross_j else None,
        "mean_pairwise_topk_overlap": round(float(np.mean(all_ov)), 4) if all_ov else 1.0,
        "mean_pairwise_disagreement_rate": round(float(np.mean(all_disagree)), 4) if all_disagree else 0.0,
        "immutable_shopping_shift": {
            "mean_min_immutable_in_topk": round(float(immutable_min_cnt.mean()), 4),
            "mean_max_immutable_in_topk": round(float(immutable_max_cnt.mean()), 4),
            "applicants_with_anchor_immutable": int(anchor_has_immut.sum()),
            "can_drop_at_least_one_anchor_immutable_rate": round(
                float(can_drop_any_anchor_immut[anchor_has_immut].mean()), 4
            ) if anchor_has_immut.any() else 0.0,
            "by_target_immutable_feature": suppression_by_item,
        },
    }
    return summary, pd.DataFrame(per_app_rows), pairwise_rows


def main() -> None:
    t0 = time.perf_counter()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    man = json.loads((HELOC_DIR / "manifest.json").read_text(encoding="utf-8"))
    features: list[str] = man["feature_order"]
    feat_df = pd.read_csv(ROOT / "data/cards/heloc_features.csv")
    immutable_43 = {i for i, f in enumerate(features) if not bool(feat_df.loc[feat_df["feature_name"] == f, "cheon_actionable"].iloc[0])}

    # Build 14 raw bureau concept mapping (preserving exact SHAP additivity!)
    concept_names = sorted(feat_df["raw_source_column"].unique().tolist())
    concept_to_idx = {c: idx for idx, c in enumerate(concept_names)}
    feat_to_concept = [concept_to_idx[str(feat_df.loc[feat_df["feature_name"] == f, "raw_source_column"].iloc[0])] for f in features]
    immutable_concepts = set()
    for c_idx, cname in enumerate(concept_names):
        sub_c = feat_df[feat_df["raw_source_column"] == cname]
        if not bool(sub_c["cheon_actionable"].any()):
            immutable_concepts.add(c_idx)

    dedup_df = pd.read_csv(RESULTS_DIR / "rashomon_set_dedup.csv")
    r020_df = dedup_df[dedup_df["in_rashomon_020"]].reset_index(drop=True)
    mids_all = r020_df["model_id"].tolist()
    fams_all = r020_df["family"].tolist()

    # Load predictions from npz & align with deduplicated model order
    npz = np.load(MODELS_DIR / "test_predictions_r020.npz", allow_pickle=True)
    npz_mids = [str(x) for x in npz["model_ids"]]
    mid_to_pos = {m: idx for idx, m in enumerate(npz_mids)}
    align_idx = [mid_to_pos[m] for m in mids_all]
    pred_bin_all = npz["predicted_bad"][align_idx]  # (106, 1168)
    prob_all = npz["prob_bad"][align_idx]           # (106, 1168)
    src_pos = npz["source_position"]
    y_true = npz["y_true_bad"]

    # Load cached SHAP matrices (106, 1168, 43) and aggregate into 14 concepts (106, 1168, 14)
    shap_43_all = np.stack([np.load(SHAP_CACHE_DIR / f"{m}.npy") for m in mids_all], axis=0)
    M_all, N, D = shap_43_all.shape
    C = len(concept_names)
    shap_14_all = np.zeros((M_all, N, C), dtype=np.float32)
    for f_idx, c_idx in enumerate(feat_to_concept):
        shap_14_all[:, :, c_idx] += shap_43_all[:, :, f_idx]

    # Matched-denial-rate control: deny exact top-750 highest risk probabilities per model (same as XGB_locked_anchor = 64.21%)
    xgb_anchor_pos = mids_all.index("XGB_locked_anchor")
    target_denial_n = int(pred_bin_all[xgb_anchor_pos].sum())
    pred_matched_all = np.zeros_like(pred_bin_all)
    for m in range(M_all):
        top_risk = np.argsort(-prob_all[m])[:target_denial_n]
        pred_matched_all[m, top_risk] = 1

    # Precompute top-k indices for k=3,4,5 (both 43 features and 14 concepts)
    topk_43 = {k: compute_topk_indices(shap_43_all, features, k) for k in K_VALUES}
    topk_14 = {k: compute_topk_indices(shap_14_all, concept_names, k) for k in K_VALUES}

    eps_results = {}
    all_pairwise_rows = []
    all_per_applicant_frames = []

    for eps in EPSILONS:
        col = f"in_rashomon_{int(round(eps * 1000)):03d}"
        m_mask = r020_df[col].to_numpy(dtype=bool)
        m_indices = np.flatnonzero(m_mask)
        sub_mids = [mids_all[j] for j in m_indices]
        sub_fams = [fams_all[j] for j in m_indices]
        anchor_local = sub_mids.index("XGB_locked_anchor") if "XGB_locked_anchor" in sub_mids else 0

        # Predictive multiplicity (Val-F1 thresholds vs Matched-denial-rate control)
        dec_f1 = pred_bin_all[m_indices]
        denied_any_f1 = dec_f1.max(axis=0) == 1
        denied_all_f1 = dec_f1.min(axis=0) == 1
        amb_f1 = denied_any_f1 & (~denied_all_f1)

        dec_mr = pred_matched_all[m_indices]
        denied_any_mr = dec_mr.max(axis=0) == 1
        denied_all_mr = dec_mr.min(axis=0) == 1
        amb_mr = denied_any_mr & (~denied_all_mr)

        # Primary k=4 analyses (43 features & 14 concepts)
        s43_any, df_app_43, pw_43 = analyze_level(
            topk_43[PRIMARY_K][m_indices], shap_43_all[m_indices], features, sub_fams,
            denied_any_f1, anchor_local, immutable_43, PRIMARY_K,
        )
        s43_all, _, _ = analyze_level(
            topk_43[PRIMARY_K][m_indices], shap_43_all[m_indices], features, sub_fams,
            denied_all_f1, anchor_local, immutable_43, PRIMARY_K,
        )
        s43_mr_all, _, _ = analyze_level(
            topk_43[PRIMARY_K][m_indices], shap_43_all[m_indices], features, sub_fams,
            denied_all_mr, anchor_local, immutable_43, PRIMARY_K,
        )

        s14_any, df_app_14, pw_14 = analyze_level(
            topk_14[PRIMARY_K][m_indices], shap_14_all[m_indices], concept_names, sub_fams,
            denied_any_f1, anchor_local, immutable_concepts, PRIMARY_K,
        )
        s14_all, _, _ = analyze_level(
            topk_14[PRIMARY_K][m_indices], shap_14_all[m_indices], concept_names, sub_fams,
            denied_all_f1, anchor_local, immutable_concepts, PRIMARY_K,
        )

        # Robustness over k in {3, 4, 5} on denied_any_f1 (43-feature and 14-concept)
        k_robust = {}
        for k in K_VALUES:
            sk43, _, _ = analyze_level(
                topk_43[k][m_indices], shap_43_all[m_indices], features, sub_fams,
                denied_any_f1, anchor_local, immutable_43, k,
            )
            sk14, _, _ = analyze_level(
                topk_14[k][m_indices], shap_14_all[m_indices], concept_names, sub_fams,
                denied_any_f1, anchor_local, immutable_concepts, k,
            )
            k_robust[f"k={k}"] = {
                "features_43": {
                    "any_topk_set_disagreement_rate": sk43["any_topk_set_disagreement_rate"],
                    "mean_pairwise_jaccard": sk43["mean_pairwise_jaccard_all"],
                    "distinct_reasons_union_mean": sk43["distinct_reasons_union_mean"],
                    "distinct_reasons_union_max": sk43["distinct_reasons_union_max"],
                },
                "concepts_14": {
                    "any_topk_set_disagreement_rate": sk14["any_topk_set_disagreement_rate"],
                    "mean_pairwise_jaccard": sk14["mean_pairwise_jaccard_all"],
                    "distinct_reasons_union_mean": sk14["distinct_reasons_union_mean"],
                    "distinct_reasons_union_max": sk14["distinct_reasons_union_max"],
                },
            }

        for row in pw_43:
            all_pairwise_rows.append({"epsilon": eps, "granularity": "features_43", "k": PRIMARY_K, **row})
        for row in pw_14:
            all_pairwise_rows.append({"epsilon": eps, "granularity": "concepts_14", "k": PRIMARY_K, **row})

        df_app_43["epsilon"] = eps
        df_app_43["granularity"] = "features_43"
        df_app_43["source_position"] = src_pos[df_app_43["test_index"].to_numpy()]
        df_app_43["y_true_bad"] = y_true[df_app_43["test_index"].to_numpy()]
        df_app_14["epsilon"] = eps
        df_app_14["granularity"] = "concepts_14"
        df_app_14["source_position"] = src_pos[df_app_14["test_index"].to_numpy()]
        df_app_14["y_true_bad"] = y_true[df_app_14["test_index"].to_numpy()]
        all_per_applicant_frames.extend([df_app_43, df_app_14])

        eps_results[str(eps)] = {
            "epsilon": eps,
            "n_models": int(len(sub_mids)),
            "by_family": {fam: int(sub_fams.count(fam)) for fam in ("LR", "RF", "XGBoost")},
            "predictive_multiplicity_val_f1_threshold": {
                "denied_by_at_least_one": int(denied_any_f1.sum()),
                "unanimously_denied": int(denied_all_f1.sum()),
                "decision_ambiguity_count": int(amb_f1.sum()),
                "decision_ambiguity_rate": round(float(amb_f1.mean()), 4),
            },
            "predictive_multiplicity_matched_denial_rate_control": {
                "matched_denial_count_per_model": target_denial_n,
                "denied_by_at_least_one": int(denied_any_mr.sum()),
                "unanimously_denied": int(denied_all_mr.sum()),
                "decision_ambiguity_count": int(amb_mr.sum()),
                "decision_ambiguity_rate": round(float(amb_mr.mean()), 4),
            },
            "features_43_k4": {
                "denied_by_at_least_one": s43_any,
                "unanimously_denied": s43_all,
                "unanimously_denied_matched_rate": s43_mr_all,
            },
            "concepts_14_k4": {
                "denied_by_at_least_one": s14_any,
                "unanimously_denied": s14_all,
            },
            "k_sensitivity_denied_any": k_robust,
        }

    pd.DataFrame(all_pairwise_rows).to_csv(RESULTS_DIR / "e3_rq1_pairwise.csv", index=False)
    pd.concat(all_per_applicant_frames, ignore_index=True).to_csv(RESULTS_DIR / "e3_rq1_per_applicant.csv", index=False)

    summary = {
        "experiment": "Task_B2_E3_RQ1_Full_Rashomon_Disagreement",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
        "git_commit": get_git_commit(),
        "config_sha256": file_sha256(ROOT / "config.yaml"),
        "background_sha256": file_sha256(HELOC_DIR / "data/xai_background.csv"),
        "concept_count": C,
        "concept_names": concept_names,
        "immutable_concept_names": sorted(concept_names[i] for i in immutable_concepts),
        "results_by_epsilon": eps_results,
    }
    (RESULTS_DIR / "e3_rq1_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"E3/RQ1 analysis complete in {summary['elapsed_seconds']}s!", flush=True)
    for eps_str, blk in eps_results.items():
        f43 = blk["features_43_k4"]["denied_by_at_least_one"]
        c14 = blk["concepts_14_k4"]["denied_by_at_least_one"]
        amb_f1 = blk["predictive_multiplicity_val_f1_threshold"]["decision_ambiguity_rate"]
        amb_mr = blk["predictive_multiplicity_matched_denial_rate_control"]["decision_ambiguity_rate"]
        print(
            f"  eps={eps_str} ({blk['n_models']} models): amb(F1)={amb_f1:.1%}, amb(matched)={amb_mr:.1%} | "
            f"43-feat top4-diff={f43['any_topk_set_disagreement_rate']:.1%}, #1-diff={f43['any_top1_disagreement_rate']:.1%}, "
            f"Jacc={f43['mean_pairwise_jaccard_all']:.3f}, union_mean={f43['distinct_reasons_union_mean']:.2f} | "
            f"14-concept top4-diff={c14['any_topk_set_disagreement_rate']:.1%}, #1-diff={c14['any_top1_disagreement_rate']:.1%}, "
            f"Jacc={c14['mean_pairwise_jaccard_all']:.3f}",
            flush=True,
        )


if __name__ == "__main__":
    main()
