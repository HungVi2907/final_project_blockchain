"""Task B1 — Deduplicate R(0.02) Rashomon set and compute/cache exact interventional SHAP
matrices (1,168 x 43) on the fixed 100-row HELOC background (`xai_background.csv`)
using multi-core workers, verifying additivity on 100% of models.
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor, as_completed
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
import xgboost as xgb

ROOT = Path(__file__).resolve().parents[1]
HELOC_DIR = ROOT / "artifacts" / "heloc_standard_v1"
MODELS_DIR = ROOT / "artifacts" / "rashomon_models"
SHAP_CACHE_DIR = ROOT / "artifacts" / "rashomon_shap"
RESULTS_DIR = ROOT / "results"
DUPLICATE_IDS_TO_DROP = {"LR_l2_C0p01_s2338"}  # Exact identical fit to LR_locked_anchor (C=0.01, L2, seed=2338)


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def get_git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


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


def compute_one_model(args: tuple[str, str, str, str, str, list[str]]) -> dict:
    model_id, family, model_path_str, test_csv_str, bg_csv_str, features = args
    warnings.filterwarnings("ignore")
    t0 = time.perf_counter()

    out_npy = SHAP_CACHE_DIR / f"{model_id}.npy"
    test_df = pd.read_csv(test_csv_str)
    bg_df = pd.read_csv(bg_csv_str)
    X_test = test_df[features]
    X_bg = bg_df[features]

    model_obj = joblib.load(model_path_str)

    if family == "LR":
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
        explainer_name = "linear_interventional_shap_log_odds"
    elif family == "XGBoost":
        import shap
        _install_shap_xgb_compat()
        explainer = shap.TreeExplainer(
            model_obj,
            data=X_bg,
            feature_perturbation="interventional",
            model_output="raw",
        )
        contribs = np.asarray(explainer.shap_values(X_test, check_additivity=False), dtype=float)
        base = float(np.asarray(explainer.expected_value).reshape(-1)[0])
        margins = model_obj.get_booster().predict(xgb.DMatrix(X_test), output_margin=True)
        max_res = float(np.max(np.abs(base + contribs.sum(axis=1) - margins)))
        explainer_name = "interventional_treeshap_raw_margin"
    elif family == "RF":
        import shap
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
        explainer_name = "interventional_treeshap_probability"
    else:
        raise ValueError(f"Unknown family: {family}")

    if max_res > 1e-4:
        raise ValueError(f"Additivity check failed for {model_id}: max_res={max_res}")

    SHAP_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    np.save(out_npy, contribs.astype(np.float32))
    return {
        "model_id": model_id,
        "family": family,
        "explainer": explainer_name,
        "base_value": base,
        "max_additivity_residual": max_res,
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
        "cache_file": f"artifacts/rashomon_shap/{model_id}.npy",
    }


def main() -> None:
    t_start = time.perf_counter()
    SHAP_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    man = json.loads((HELOC_DIR / "manifest.json").read_text(encoding="utf-8"))
    features: list[str] = man["feature_order"]

    rash_df = pd.read_csv(RESULTS_DIR / "rashomon_set.csv")
    dedup_df = rash_df[~rash_df["model_id"].isin(DUPLICATE_IDS_TO_DROP)].reset_index(drop=True)
    dedup_df.to_csv(RESULTS_DIR / "rashomon_set_dedup.csv", index=False)

    r020 = dedup_df[dedup_df["in_rashomon_020"]].copy()
    test_csv = str(HELOC_DIR / "data/test.csv")
    bg_csv = str(HELOC_DIR / "data/xai_background.csv")

    tasks = [
        (
            str(row["model_id"]),
            str(row["family"]),
            str(MODELS_DIR / f"{row['model_id']}.joblib"),
            test_csv,
            bg_csv,
            features,
        )
        for _, row in r020.iterrows()
    ]
    print(f"Computing interventional SHAP for {len(tasks)} deduplicated R(0.02) models across 6 workers...", flush=True)

    records = []
    done_cnt = 0
    with ProcessPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(compute_one_model, t) for t in tasks]
        for fut in as_completed(futs):
            rec = fut.result()
            records.append(rec)
            done_cnt += 1
            if done_cnt % 15 == 0 or done_cnt == len(tasks):
                print(f"  progress: {done_cnt}/{len(tasks)} models completed ({round(time.perf_counter() - t_start, 1)}s)", flush=True)

    records.sort(key=lambda r: r["model_id"])
    max_res_by_family = {}
    for fam in ("LR", "RF", "XGBoost"):
        vals = [r["max_additivity_residual"] for r in records if r["family"] == fam]
        max_res_by_family[fam] = max(vals) if vals else 0.0

    audit = {
        "experiment": "Task_B1_Rashomon_SHAP_Cache",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_seconds": round(time.perf_counter() - t_start, 2),
        "git_commit": get_git_commit(),
        "config_sha256": file_sha256(ROOT / "config.yaml"),
        "background_sha256": file_sha256(HELOC_DIR / "data/xai_background.csv"),
        "dropped_exact_duplicates": sorted(DUPLICATE_IDS_TO_DROP),
        "deduplicated_counts": {
            "R(0.005)": int(dedup_df["in_rashomon_005"].sum()),
            "R(0.010)": int(dedup_df["in_rashomon_010"].sum()),
            "R(0.020)": int(dedup_df["in_rashomon_020"].sum()),
        },
        "models_computed": len(records),
        "max_additivity_residual_by_family": max_res_by_family,
        "all_passed_additivity_1e4": all(r["max_additivity_residual"] <= 1e-4 for r in records),
        "models": records,
    }
    (RESULTS_DIR / "e3_shap_audit.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in audit.items() if k != "models"}, indent=2), flush=True)


if __name__ == "__main__":
    main()
