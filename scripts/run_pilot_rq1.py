"""Task A4 — Pilot RQ1: Measure top-k (k=4) credit-denial explanation disagreement
across the three statistically indistinguishable locked HELOC models (LR, RF, XGBoost)
using the exact same 100-row fixed SHAP background (`xai_background.csv`).
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess

import joblib
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import shap
import shap.explainers._tree as _shap_tree

_orig_decode_ubj = _shap_tree.decode_ubjson_buffer


def _compat_decode_ubjson_buffer(fd):
    jmodel = _orig_decode_ubj(fd)
    try:
        lmp = jmodel["learner"]["learner_model_param"]
        bs = lmp.get("base_score")
        if isinstance(bs, str) and bs.startswith("[") and bs.endswith("]"):
            lmp["base_score"] = bs[1:-1]
    except Exception:
        pass
    return jmodel


_shap_tree.decode_ubjson_buffer = _compat_decode_ubjson_buffer

ROOT = Path(__file__).resolve().parents[1]
HELOC_DIR = ROOT / "artifacts" / "heloc_standard_v1"
RESULTS_DIR = ROOT / "results"
TOP_K = 4
PAIRS = (("LR", "RF"), ("LR", "XGB"), ("RF", "XGB"))


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def get_git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


def extract_shap_values(model_key: str, model_obj, X_test: pd.DataFrame, X_bg: pd.DataFrame) -> tuple[np.ndarray, float]:
    """Return (n_test, n_features) Bad-oriented SHAP contributions and max additivity residual."""
    if model_key == "LR":
        scaler = model_obj.named_steps["scale"]
        clf = model_obj.named_steps["model"]
        X_te_s = scaler.transform(X_test)
        mu_bg = scaler.transform(X_bg).mean(axis=0)
        w = clf.coef_[0]
        b = float(clf.intercept_[0])
        base = b + float(mu_bg @ w)
        contribs = (X_te_s - mu_bg) * w
        margins = model_obj.decision_function(X_test)
        max_res = float(np.max(np.abs(base + contribs.sum(axis=1) - margins)))
        return contribs, max_res

    if model_key == "RF":
        explainer = shap.TreeExplainer(
            model_obj,
            data=X_bg,
            feature_perturbation="interventional",
            model_output="probability",
        )
        sv = explainer.shap_values(X_test, check_additivity=False)
        if isinstance(sv, list):
            contribs = np.asarray(sv[1], dtype=float)
            base = float(np.asarray(explainer.expected_value)[1])
        elif sv.ndim == 3:
            contribs = np.asarray(sv[:, :, 1], dtype=float)
            base = float(np.asarray(explainer.expected_value)[1])
        else:
            contribs = np.asarray(sv, dtype=float)
            base = float(explainer.expected_value)
        probs = model_obj.predict_proba(X_test)[:, 1]
        max_res = float(np.max(np.abs(base + contribs.sum(axis=1) - probs)))
        return contribs, max_res

    if model_key == "XGB":
        explainer = shap.TreeExplainer(
            model_obj,
            data=X_bg,
            feature_perturbation="interventional",
            model_output="raw",
        )
        contribs = np.asarray(explainer.shap_values(X_test, check_additivity=False), dtype=float)
        base = float(np.asarray(explainer.expected_value).reshape(-1)[0])
        import xgboost as xgb
        margins = model_obj.get_booster().predict(xgb.DMatrix(X_test), output_margin=True)
        max_res = float(np.max(np.abs(base + contribs.sum(axis=1) - margins)))
        return contribs, max_res

    raise ValueError(f"Unknown model key: {model_key}")


def top_k_features(shap_row: np.ndarray, feature_names: list[str], k: int = TOP_K, mode: str = "adverse") -> list[str]:
    """Rank features deterministically with ascending feature-name tie-breaker."""
    scores = shap_row if mode == "adverse" else np.abs(shap_row)
    ranked = sorted(range(len(feature_names)), key=lambda i: (-float(scores[i]), feature_names[i]))
    return [feature_names[i] for i in ranked[:k]]


def jaccard(a: list[str], b: list[str]) -> float:
    sa, sb = set(a), set(b)
    return len(sa & sb) / len(sa | sb)


def overlap_k(a: list[str], b: list[str], k: int = TOP_K) -> float:
    return len(set(a) & set(b)) / k


def bootstrap_ci(values: np.ndarray, seed: int = 2338, repeats: int = 2000) -> list[float]:
    rng = np.random.default_rng(seed)
    n = len(values)
    means = np.empty(repeats, dtype=float)
    for r in range(repeats):
        idx = rng.integers(0, n, size=n)
        means[r] = float(np.mean(values[idx]))
    return [round(float(np.quantile(means, 0.025)), 4), round(float(np.quantile(means, 0.975)), 4)]


def summarize_subset(df_sub: pd.DataFrame) -> dict:
    any_set_diff = df_sub["any_top4_set_diff"].to_numpy(dtype=float)
    any_top1_diff = df_sub["any_top1_diff"].to_numpy(dtype=float)
    union_sizes = df_sub["distinct_reasons_union"].to_numpy(dtype=float)
    mean_jacc = df_sub["mean_jaccard"].to_numpy(dtype=float)

    pair_stats = {}
    for m1, m2 in PAIRS:
        key = f"{m1}_vs_{m2}"
        j = df_sub[f"jaccard_{key}"].to_numpy(dtype=float)
        ov = df_sub[f"overlap_{key}"].to_numpy(dtype=float)
        sp = df_sub[f"spearman_{key}"].to_numpy(dtype=float)
        diff = (j < 1.0).astype(float)
        pair_stats[key] = {
            "top4_set_disagreement_rate": round(float(diff.mean()), 4),
            "mean_jaccard": round(float(j.mean()), 4),
            "mean_top4_overlap": round(float(ov.mean()), 4),
            "mean_spearman_rank_corr": round(float(sp.mean()), 4),
        }

    return {
        "n_profiles": int(len(df_sub)),
        "any_top4_set_disagreement_rate": round(float(any_set_diff.mean()), 4),
        "any_top4_set_disagreement_ci95": bootstrap_ci(any_set_diff),
        "any_top1_reason_disagreement_rate": round(float(any_top1_diff.mean()), 4),
        "any_top1_reason_disagreement_ci95": bootstrap_ci(any_top1_diff),
        "mean_pairwise_jaccard": round(float(mean_jacc.mean()), 4),
        "mean_pairwise_jaccard_ci95": bootstrap_ci(mean_jacc),
        "distinct_reasons_union_mean": round(float(union_sizes.mean()), 4),
        "distinct_reasons_union_median": float(np.median(union_sizes)),
        "distinct_reasons_union_max": int(union_sizes.max()),
        "all_top4_immutable_rate": {
            m: round(float((df_sub[f"immutable_in_top4_{m}"] == TOP_K).mean()), 4)
            for m in ("LR", "RF", "XGB")
        },
        "mean_immutable_share_in_top4": {
            m: round(float((df_sub[f"immutable_in_top4_{m}"] / TOP_K).mean()), 4)
            for m in ("LR", "RF", "XGB")
        },
        "pairwise": pair_stats,
    }


def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    man = json.loads((HELOC_DIR / "manifest.json").read_text(encoding="utf-8"))
    feature_names: list[str] = man["feature_order"]

    feat_meta = pd.read_csv(ROOT / "data/cards/heloc_features.csv")
    immutable_features = set(feat_meta[~feat_meta["cheon_actionable"]]["feature_name"])

    test_df = pd.read_csv(HELOC_DIR / "data/test.csv")
    bg_df = pd.read_csv(HELOC_DIR / "data/xai_background.csv")
    X_test = test_df[feature_names]
    X_bg = bg_df[feature_names]

    preds = pd.read_csv(HELOC_DIR / "results/predictions.csv")
    test_preds = preds[preds["split"] == "test"]
    piv_pred = test_preds.pivot(index="source_position", columns="model", values="predicted_bad").loc[test_df["source_position"]]
    piv_prob = test_preds.pivot(index="source_position", columns="model", values="p_bad").loc[test_df["source_position"]]

    models = {
        "LR": joblib.load(HELOC_DIR / "models/LR.joblib"),
        "XGB": joblib.load(HELOC_DIR / "models/XGB.joblib"),
        "RF": joblib.load(HELOC_DIR / "models/RF.joblib"),
    }

    shap_mats = {}
    residuals = {}
    for m_key, m_obj in models.items():
        mat, max_res = extract_shap_values(m_key, m_obj, X_test, X_bg)
        if max_res > 1e-4:
            raise ValueError(f"SHAP additivity residual too high for {m_key}: {max_res}")
        shap_mats[m_key] = mat
        residuals[m_key] = max_res

    rows_adverse = []
    rows_abs = []
    for i in range(len(test_df)):
        src_pos = int(test_df.iloc[i]["source_position"])
        y_true = int(test_df.iloc[i]["label"])
        d_lr = int(piv_pred.loc[src_pos, "LR"])
        d_rf = int(piv_pred.loc[src_pos, "RF"])
        d_xgb = int(piv_pred.loc[src_pos, "XGB"])

        for mode, collector in (("adverse", rows_adverse), ("abs", rows_abs)):
            tops = {m: top_k_features(shap_mats[m][i], feature_names, TOP_K, mode=mode) for m in ("LR", "RF", "XGB")}
            sets = [set(tops[m]) for m in ("LR", "RF", "XGB")]
            any_set_diff = int(not (sets[0] == sets[1] == sets[2]))
            any_top1_diff = int(len({tops["LR"][0], tops["RF"][0], tops["XGB"][0]}) > 1)
            union_cnt = len(sets[0] | sets[1] | sets[2])

            rec = {
                "test_index": i,
                "source_position": src_pos,
                "y_true_bad": y_true,
                "denied_LR": d_lr,
                "denied_RF": d_rf,
                "denied_XGB": d_xgb,
                "denied_any": int(max(d_lr, d_rf, d_xgb) == 1),
                "denied_all3": int(min(d_lr, d_rf, d_xgb) == 1),
                "p_bad_LR": round(float(piv_prob.loc[src_pos, "LR"]), 6),
                "p_bad_RF": round(float(piv_prob.loc[src_pos, "RF"]), 6),
                "p_bad_XGB": round(float(piv_prob.loc[src_pos, "XGB"]), 6),
                "top4_LR": "|".join(tops["LR"]),
                "top4_RF": "|".join(tops["RF"]),
                "top4_XGB": "|".join(tops["XGB"]),
                "any_top4_set_diff": any_set_diff,
                "any_top1_diff": any_top1_diff,
                "distinct_reasons_union": union_cnt,
            }
            j_list = []
            for m1, m2 in PAIRS:
                key = f"{m1}_vs_{m2}"
                jv = jaccard(tops[m1], tops[m2])
                ov = overlap_k(tops[m1], tops[m2], TOP_K)
                s1 = shap_mats[m1][i] if mode == "adverse" else np.abs(shap_mats[m1][i])
                s2 = shap_mats[m2][i] if mode == "adverse" else np.abs(shap_mats[m2][i])
                sp = float(spearmanr(s1, s2).statistic)
                rec[f"jaccard_{key}"] = round(jv, 6)
                rec[f"overlap_{key}"] = round(ov, 6)
                rec[f"spearman_{key}"] = round(sp, 6)
                j_list.append(jv)
            rec["mean_jaccard"] = round(float(np.mean(j_list)), 6)
            for m in ("LR", "RF", "XGB"):
                rec[f"immutable_in_top4_{m}"] = int(sum(f in immutable_features for f in tops[m]))
            collector.append(rec)

    df_adv = pd.DataFrame(rows_adverse)
    df_abs = pd.DataFrame(rows_abs)
    df_adv.to_csv(RESULTS_DIR / "pilot_rq1_disagreement.csv", index=False)

    summary = {
        "experiment": "Task_A4_Pilot_RQ1_3_Locked_Models",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "git_commit": get_git_commit(),
        "config_sha256": file_sha256(ROOT / "config.yaml"),
        "background_path": "artifacts/heloc_standard_v1/data/xai_background.csv",
        "background_rows": len(X_bg),
        "background_sha256": file_sha256(HELOC_DIR / "data/xai_background.csv"),
        "top_k": TOP_K,
        "explainers": {
            "LR": "linear_interventional_shap (log-odds space)",
            "RF": "interventional_treeshap (probability space, shap.TreeExplainer)",
            "XGB": "interventional_treeshap (raw log-odds margin space, shap.TreeExplainer)",
        },
        "max_additivity_residuals": residuals,
        "predictive_multiplicity": {
            "n_test_total": len(df_adv),
            "denied_LR": int(df_adv["denied_LR"].sum()),
            "denied_RF": int(df_adv["denied_RF"].sum()),
            "denied_XGB": int(df_adv["denied_XGB"].sum()),
            "denied_by_at_least_one_model": int(df_adv["denied_any"].sum()),
            "denied_unanimously_by_all_three": int(df_adv["denied_all3"].sum()),
            "decision_ambiguity_count": int((df_adv["denied_any"] != df_adv["denied_all3"]).sum()),
            "decision_ambiguity_rate": round(float((df_adv["denied_any"] != df_adv["denied_all3"]).mean()), 4),
        },
        "adverse_denial_reasons_positive_shap": {
            "denied_by_at_least_one_model": summarize_subset(df_adv[df_adv["denied_any"] == 1]),
            "unanimously_denied_by_all_three": summarize_subset(df_adv[df_adv["denied_all3"] == 1]),
            "all_test_profiles": summarize_subset(df_adv),
        },
        "magnitude_attribution_abs_shap_check": {
            "denied_by_at_least_one_model": summarize_subset(df_abs[df_abs["denied_any"] == 1]),
            "unanimously_denied_by_all_three": summarize_subset(df_abs[df_abs["denied_all3"] == 1]),
        },
    }
    (RESULTS_DIR / "pilot_rq1_3models.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
