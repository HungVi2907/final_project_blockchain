"""Run comparable multi-model (LR, RF, XGBoost) prediction benchmarks on:
  1. Statlog German Credit (UCI 144, raw 20 attributes)
  2. Taiwan Credit Card Default (UCI 350, 23 attributes)
  3. Give Me Some Credit (10 raw attributes, leak-free split without test resampling)

Saves full artifacts (models, per-seed runs, predictions, manifests) under
`artifacts/multidataset_eval_2026-12-11/` and clean reference comparison tables
(including existing FICO HELOC and German Credit Cheon T7-01 baselines) under
`docs/references/multidataset_eval_2026-12-11/`.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version as pkg_version
import json
import math
from pathlib import Path
import platform
import sys
import time

import joblib
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    log_loss,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from credit_audit.data import FEATURES as TAIWAN_FEATURES, TARGET as TAIWAN_TARGET, load_taiwan


SEEDS_7 = (2338, 2339, 2340, 2341, 2342, 2343, 2344)
GERMAN_CV_SEEDS = (2338, 2339, 2340)
GERMAN_CV_FOLDS = 5
PRIMARY_SEED = 2338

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
GERMAN_NUM_COLS = [
    "duration_months",
    "credit_amount",
    "installment_rate",
    "residence_since",
    "age_years",
    "existing_credits",
    "liable_persons",
]
GERMAN_CAT_COLS = [c for c in GERMAN_UCI144_COLUMNS[:-1] if c not in GERMAN_NUM_COLS]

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


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def sanitize_json(obj):
    if isinstance(obj, dict):
        return {k: sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_json(v) for v in obj]
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    return obj


def write_json(path: Path, payload: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(sanitize_json(payload), indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def choose_threshold_f1(y_true: np.ndarray, probs: np.ndarray) -> float:
    precision, recall, thresholds = precision_recall_curve(y_true, probs)
    denom = precision[:-1] + recall[:-1]
    f1 = np.divide(2 * precision[:-1] * recall[:-1], denom, out=np.zeros_like(denom), where=denom > 0)
    return float(thresholds[np.flatnonzero(f1 == f1.max())[-1]])


def compute_metrics(y_true: np.ndarray, probs: np.ndarray, threshold: float) -> dict[str, float]:
    preds = (probs >= threshold).astype(int)
    probs_clipped = np.clip(probs, 1e-15, 1.0 - 1e-15)
    return {
        "roc_auc": float(roc_auc_score(y_true, probs)),
        "ap": float(average_precision_score(y_true, probs)),
        "precision": float(precision_score(y_true, preds, zero_division=0)),
        "recall": float(recall_score(y_true, preds, zero_division=0)),
        "f1": float(f1_score(y_true, preds, zero_division=0)),
        "brier": float(brier_score_loss(y_true, probs)),
        "log_loss": float(log_loss(y_true, probs_clipped)),
    }


def t_ci_95(values: list[float]) -> tuple[float, float, float, float]:
    arr = np.asarray(values, dtype=float)
    mean_v = float(arr.mean())
    if len(arr) <= 1:
        return mean_v, 0.0, mean_v, mean_v
    sd_v = float(arr.std(ddof=1))
    if sd_v == 0.0:
        return mean_v, 0.0, mean_v, mean_v
    se = sd_v / math.sqrt(len(arr))
    half = float(stats.t.ppf(0.975, df=len(arr) - 1) * se)
    return mean_v, sd_v, mean_v - half, mean_v + half


def build_preprocessor(kind: str) -> ColumnTransformer | Pipeline:
    if kind == "german_uci144":
        return ColumnTransformer(
            transformers=[
                ("num", Pipeline([("imputer", SimpleImputer(strategy="median")), ("scale", StandardScaler())]), GERMAN_NUM_COLS),
                ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), GERMAN_CAT_COLS),
            ],
            remainder="drop",
        )
    if kind == "givemecredit":
        return Pipeline([
            ("imputer", SimpleImputer(strategy="median", add_indicator=True)),
            ("scale", StandardScaler()),
        ])
    if kind == "taiwan_uci350":
        return Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scale", StandardScaler()),
        ])
    raise ValueError(f"Unknown preprocessor kind: {kind}")


def build_tree_preprocessor(kind: str) -> ColumnTransformer | Pipeline:
    if kind == "german_uci144":
        return ColumnTransformer(
            transformers=[
                ("num", SimpleImputer(strategy="median"), GERMAN_NUM_COLS),
                ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), GERMAN_CAT_COLS),
            ],
            remainder="drop",
        )
    if kind == "givemecredit":
        return Pipeline([("imputer", SimpleImputer(strategy="median", add_indicator=True))])
    if kind == "taiwan_uci350":
        return Pipeline([("imputer", SimpleImputer(strategy="median"))])
    raise ValueError(f"Unknown preprocessor kind: {kind}")


def make_model_specs(dataset_kind: str, seed: int, fast_grid: bool = False) -> dict[str, tuple[Pipeline, dict]]:
    lr_pipe = Pipeline([
        ("prep", build_preprocessor(dataset_kind)),
        ("model", LogisticRegression(max_iter=3000, random_state=seed)),
    ])
    rf_pipe = Pipeline([
        ("prep", build_tree_preprocessor(dataset_kind)),
        ("model", RandomForestClassifier(
            n_estimators=200 if fast_grid else 300,
            random_state=seed,
            n_jobs=-1,
        )),
    ])
    xgb_pipe = Pipeline([
        ("prep", build_tree_preprocessor(dataset_kind)),
        ("model", XGBClassifier(
            random_state=seed,
            n_jobs=-1,
            tree_method="hist",
            eval_metric="logloss",
        )),
    ])
    if fast_grid:
        lr_grid = {"model__C": [0.01, 0.1, 1.0, 10.0]}
        rf_grid = {"model__max_depth": [8, 16], "model__min_samples_leaf": [10, 25]}
        xgb_grid = {
            "model__max_depth": [3, 5],
            "model__learning_rate": [0.05, 0.1],
            "model__n_estimators": [150, 300],
        }
    else:
        lr_grid = {"model__C": [0.01, 0.1, 1.0, 10.0]}
        rf_grid = {"model__max_depth": [8, 16, None], "model__min_samples_leaf": [4, 12]}
        xgb_grid = {
            "model__max_depth": [2, 4],
            "model__learning_rate": [0.03, 0.1],
            "model__n_estimators": [100, 250],
        }
    return {
        "LR": (lr_pipe, lr_grid),
        "RF": (rf_pipe, rf_grid),
        "XGBoost": (xgb_pipe, xgb_grid),
    }


def tune_params(
    dataset_kind: str,
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    fast_grid: bool = False,
) -> dict[str, dict]:
    cv = StratifiedKFold(n_splits=5 if not fast_grid else 3, shuffle=True, random_state=PRIMARY_SEED)
    specs = make_model_specs(dataset_kind, seed=PRIMARY_SEED, fast_grid=fast_grid)
    best_params: dict[str, dict] = {}
    for model_name, (pipe, grid) in specs.items():
        t0 = time.perf_counter()
        search = GridSearchCV(
            pipe,
            param_grid=grid,
            scoring="average_precision",
            cv=cv,
            n_jobs=1,
            refit=False,
        )
        search.fit(X_train, y_train)
        best_params[model_name] = {
            "params": search.best_params_,
            "cv_ap": float(search.best_score_),
            "tune_seconds": round(time.perf_counter() - t0, 2),
        }
        print(f"  [tune] {dataset_kind} {model_name}: cv_ap={search.best_score_:.4f} params={search.best_params_} ({best_params[model_name]['tune_seconds']}s)", flush=True)
    return best_params


def evaluate_holdout_multiseed(
    dataset_id: str,
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    X_val: pd.DataFrame,
    y_val: np.ndarray,
    X_test: pd.DataFrame,
    y_test: np.ndarray,
    source_path: Path,
    out_dir: Path,
    fast_grid: bool = False,
    split_note: str = "",
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    print(f"\n=== Running {dataset_id} (train={len(X_train)}, val={len(X_val)}, test={len(X_test)}, bad_rate_test={y_test.mean():.4f}) ===", flush=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    models_dir = out_dir / "models"
    models_dir.mkdir(parents=True, exist_ok=True)

    tuned = tune_params(dataset_id, X_train, y_train, fast_grid=fast_grid)
    runs = []
    pred_frame = pd.DataFrame({"row_index": X_test.index.to_numpy(), "y_true_bad": y_test})

    for model_name in ("LR", "RF", "XGBoost"):
        params = tuned[model_name]["params"]
        for seed in SEEDS_7:
            t0 = time.perf_counter()
            pipe, _ = make_model_specs(dataset_id, seed=seed, fast_grid=fast_grid)[model_name]
            pipe.set_params(**params)
            pipe.fit(X_train, y_train)
            val_probs = pipe.predict_proba(X_val)[:, 1]
            test_probs = pipe.predict_proba(X_test)[:, 1]
            threshold = choose_threshold_f1(y_val, val_probs)
            val_m = compute_metrics(y_val, val_probs, threshold)
            test_m = compute_metrics(y_test, test_probs, threshold)
            elapsed = round(time.perf_counter() - t0, 2)

            runs.append({
                "dataset_id": dataset_id,
                "protocol": "fixed_split_7seeds",
                "model": model_name,
                "seed": seed,
                "fold": 1,
                "train_rows": len(X_train),
                "val_rows": len(X_val),
                "test_rows": len(X_test),
                "val_roc_auc": val_m["roc_auc"],
                "val_ap": val_m["ap"],
                "threshold": threshold,
                "test_roc_auc": test_m["roc_auc"],
                "test_ap": test_m["ap"],
                "test_precision": test_m["precision"],
                "test_recall": test_m["recall"],
                "test_f1": test_m["f1"],
                "test_brier": test_m["brier"],
                "test_log_loss": test_m["log_loss"],
                "fit_seconds": elapsed,
            })

            if seed == PRIMARY_SEED:
                joblib.dump(pipe, models_dir / f"{model_name}_seed{seed}.joblib")
                pred_frame[f"{model_name}_prob_bad"] = test_probs
                pred_frame[f"{model_name}_pred_bad"] = (test_probs >= threshold).astype(int)

        sub = [r for r in runs if r["model"] == model_name]
        mean_auc, sd_auc, ci_lo, ci_hi = t_ci_95([r["test_roc_auc"] for r in sub])
        mean_ap = float(np.mean([r["test_ap"] for r in sub]))
        mean_f1 = float(np.mean([r["test_f1"] for r in sub]))
        print(
            f"  [done] {dataset_id} {model_name:7s}: Test ROC-AUC={mean_auc:.4f} (SD={sd_auc:.4f}, 95% CI [{ci_lo:.4f}, {ci_hi:.4f}]) | Test AP={mean_ap:.4f} | Test F1={mean_f1:.4f}",
            flush=True,
        )

    runs_df = pd.DataFrame(runs)
    runs_df.to_csv(out_dir / "runs.csv", index=False)
    pred_frame.to_csv(out_dir / f"predictions_seed{PRIMARY_SEED}.csv", index=False)

    summary_rows = []
    for model_name in ("LR", "RF", "XGBoost"):
        sub = runs_df[runs_df["model"] == model_name]
        auc_m, auc_sd, auc_lo, auc_hi = t_ci_95(sub["test_roc_auc"].tolist())
        ap_m, ap_sd, ap_lo, ap_hi = t_ci_95(sub["test_ap"].tolist())
        f1_m, f1_sd, _, _ = t_ci_95(sub["test_f1"].tolist())
        summary_rows.append({
            "dataset_id": dataset_id,
            "protocol": "fixed_split_7seeds",
            "model": model_name,
            "n_fits": len(sub),
            "train_rows": len(X_train),
            "val_rows": len(X_val),
            "test_rows": len(X_test),
            "n_features": X_train.shape[1],
            "test_bad_rate": round(float(y_test.mean()), 6),
            "val_ap_mean": round(float(sub["val_ap"].mean()), 6),
            "test_roc_auc_mean": round(auc_m, 6),
            "test_roc_auc_sd": round(auc_sd, 6),
            "test_roc_auc_ci95_lo": round(auc_lo, 6),
            "test_roc_auc_ci95_hi": round(auc_hi, 6),
            "test_roc_auc_min": round(float(sub["test_roc_auc"].min()), 6),
            "test_roc_auc_max": round(float(sub["test_roc_auc"].max()), 6),
            "test_ap_mean": round(ap_m, 6),
            "test_ap_sd": round(ap_sd, 6),
            "test_ap_ci95_lo": round(ap_lo, 6),
            "test_ap_ci95_hi": round(ap_hi, 6),
            "threshold_mean": round(float(sub["threshold"].mean()), 6),
            "test_precision_mean": round(float(sub["test_precision"].mean()), 6),
            "test_recall_mean": round(float(sub["test_recall"].mean()), 6),
            "test_f1_mean": round(f1_m, 6),
            "test_f1_sd": round(f1_sd, 6),
            "test_brier_mean": round(float(sub["test_brier"].mean()), 6),
            "test_log_loss_mean": round(float(sub["test_log_loss"].mean()), 6),
        })
    metrics_df = pd.DataFrame(summary_rows)
    metrics_df.to_csv(out_dir / "metrics.csv", index=False)

    best_by_ap = metrics_df.sort_values("val_ap_mean", ascending=False).iloc[0]
    manifest = {
        "dataset_id": dataset_id,
        "source_path": str(source_path.relative_to(ROOT)).replace("\\", "/"),
        "source_sha256": file_sha256(source_path),
        "protocol": "fixed_split_7seeds",
        "split_note": split_note,
        "seeds": list(SEEDS_7),
        "train_rows": int(len(X_train)),
        "val_rows": int(len(X_val)),
        "test_rows": int(len(X_test)),
        "n_raw_features": int(X_train.shape[1]),
        "feature_names": list(X_train.columns),
        "label_encoding": {"good": 0, "bad": 1},
        "bad_rate": {
            "train": round(float(y_train.mean()), 6),
            "val": round(float(y_val.mean()), 6),
            "test": round(float(y_test.mean()), 6),
        },
        "tuned_hyperparameters": tuned,
        "selected_by_val_ap": str(best_by_ap["model"]),
        "models_saved_seed": PRIMARY_SEED,
        "models_sha256": {
            m: file_sha256(models_dir / f"{m}_seed{PRIMARY_SEED}.joblib")
            for m in ("LR", "RF", "XGBoost")
        },
    }
    write_json(out_dir / "manifest.json", manifest)
    return runs_df, metrics_df, manifest


def evaluate_german_uci144(out_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    source_path = ROOT / "data" / "raw" / "german_uci144" / "german.data"
    df = pd.read_csv(source_path, sep=r"\s+", header=None, names=GERMAN_UCI144_COLUMNS)
    if len(df) != 1000 or set(df["class_raw"].unique()) != {1, 2}:
        raise ValueError(f"Unexpected UCI 144 German Credit shape/labels: {df.shape}")

    # Verify exact row-level match with Cheon's german_raw.csv
    cheon_raw = ROOT / "artifacts/cheon_iclr2025/research/iclr2025/data/german/german_raw.csv"
    matches_cheon_raw = False
    if cheon_raw.exists():
        df_cheon = pd.read_csv(cheon_raw, header=None, names=GERMAN_UCI144_COLUMNS)
        matches_cheon_raw = bool(df.equals(df_cheon))

    X = df[GERMAN_UCI144_COLUMNS[:-1]].copy()
    y = (df["class_raw"].to_numpy() == 2).astype(int)  # 1=Bad (default), 0=Good

    print(f"\n=== Running german_uci144 (n={len(df)}, features=20 raw, bad_rate={y.mean():.4f}, matches_cheon_raw={matches_cheon_raw}) ===", flush=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    models_dir = out_dir / "models"
    models_dir.mkdir(parents=True, exist_ok=True)

    # First tune hyperparameters once on a dedicated inner split (seed 2338, 80% train)
    X_tr_all, X_te_hold, y_tr_all, y_te_hold = train_test_split(
        X, y, test_size=0.20, stratify=y, random_state=PRIMARY_SEED
    )
    tuned = tune_params("german_uci144", X_tr_all, y_tr_all, fast_grid=False)

    # Protocol: 5-fold stratified CV x 3 seeds (2338-2340) = 15 fits per model (matching T7-01!)
    runs = []
    for model_name in ("LR", "RF", "XGBoost"):
        params = tuned[model_name]["params"]
        for seed in GERMAN_CV_SEEDS:
            splitter = StratifiedKFold(n_splits=GERMAN_CV_FOLDS, shuffle=True, random_state=seed)
            for fold, (tr_idx, te_idx) in enumerate(splitter.split(X, y), start=1):
                t0 = time.perf_counter()
                X_fold_tr, y_fold_tr = X.iloc[tr_idx], y[tr_idx]
                X_fold_te, y_fold_te = X.iloc[te_idx], y[te_idx]

                # Inner validation split (20% of fold train) strictly for threshold locking (no test leakage)
                X_fit, X_val, y_fit, y_val = train_test_split(
                    X_fold_tr, y_fold_tr, test_size=0.20, stratify=y_fold_tr, random_state=seed + fold
                )
                pipe, _ = make_model_specs("german_uci144", seed=seed)[model_name]
                pipe.set_params(**params)
                pipe.fit(X_fit, y_fit)
                val_probs = pipe.predict_proba(X_val)[:, 1]
                threshold = choose_threshold_f1(y_val, val_probs)
                val_m = compute_metrics(y_val, val_probs, threshold)

                # Refit on full 800-row fold train with the locked threshold to match T7-01 800/200 split
                pipe_full, _ = make_model_specs("german_uci144", seed=seed)[model_name]
                pipe_full.set_params(**params)
                pipe_full.fit(X_fold_tr, y_fold_tr)
                test_probs = pipe_full.predict_proba(X_fold_te)[:, 1]
                test_m = compute_metrics(y_fold_te, test_probs, threshold)
                elapsed = round(time.perf_counter() - t0, 2)

                runs.append({
                    "dataset_id": "german_uci144",
                    "protocol": "5fold_x_3seeds_cv",
                    "model": model_name,
                    "seed": seed,
                    "fold": fold,
                    "train_rows": len(X_fold_tr),
                    "val_rows": len(X_val),
                    "test_rows": len(X_fold_te),
                    "val_roc_auc": val_m["roc_auc"],
                    "val_ap": val_m["ap"],
                    "threshold": threshold,
                    "test_roc_auc": test_m["roc_auc"],
                    "test_ap": test_m["ap"],
                    "test_precision": test_m["precision"],
                    "test_recall": test_m["recall"],
                    "test_f1": test_m["f1"],
                    "test_brier": test_m["brier"],
                    "test_log_loss": test_m["log_loss"],
                    "fit_seconds": elapsed,
                })

        sub = [r for r in runs if r["model"] == model_name]
        auc_vals = [r["test_roc_auc"] for r in sub]
        ap_vals = [r["test_ap"] for r in sub]
        f1_vals = [r["test_f1"] for r in sub]
        print(
            f"  [done] german_uci144 {model_name:7s}: 15-fit ROC-AUC={np.mean(auc_vals):.4f} (desc SD={np.std(auc_vals, ddof=1):.4f}, range [{min(auc_vals):.4f}, {max(auc_vals):.4f}]) | AP={np.mean(ap_vals):.4f} | F1={np.mean(f1_vals):.4f}",
            flush=True,
        )

    # Also save frozen seed-2338 holdout models & test predictions for downstream XAI/audit
    X_fit0, X_val0, y_fit0, y_val0 = train_test_split(
        X_tr_all, y_tr_all, test_size=0.20, stratify=y_tr_all, random_state=PRIMARY_SEED
    )
    pred_frame = pd.DataFrame({"row_index": X_te_hold.index.to_numpy(), "y_true_bad": y_te_hold})
    for model_name in ("LR", "RF", "XGBoost"):
        pipe, _ = make_model_specs("german_uci144", seed=PRIMARY_SEED)[model_name]
        pipe.set_params(**tuned[model_name]["params"])
        pipe.fit(X_fit0, y_fit0)
        thr0 = choose_threshold_f1(y_val0, pipe.predict_proba(X_val0)[:, 1])
        pipe_full, _ = make_model_specs("german_uci144", seed=PRIMARY_SEED)[model_name]
        pipe_full.set_params(**tuned[model_name]["params"])
        pipe_full.fit(X_tr_all, y_tr_all)
        probs0 = pipe_full.predict_proba(X_te_hold)[:, 1]
        joblib.dump(pipe_full, models_dir / f"{model_name}_seed{PRIMARY_SEED}.joblib")
        pred_frame[f"{model_name}_prob_bad"] = probs0
        pred_frame[f"{model_name}_pred_bad"] = (probs0 >= thr0).astype(int)

    runs_df = pd.DataFrame(runs)
    runs_df.to_csv(out_dir / "runs.csv", index=False)
    pred_frame.to_csv(out_dir / f"predictions_seed{PRIMARY_SEED}.csv", index=False)

    summary_rows = []
    for model_name in ("LR", "RF", "XGBoost"):
        sub = runs_df[runs_df["model"] == model_name]
        auc_m = float(sub["test_roc_auc"].mean())
        auc_sd = float(sub["test_roc_auc"].std(ddof=1))
        ap_m = float(sub["test_ap"].mean())
        ap_sd = float(sub["test_ap"].std(ddof=1))
        f1_m = float(sub["test_f1"].mean())
        f1_sd = float(sub["test_f1"].std(ddof=1))
        summary_rows.append({
            "dataset_id": "german_uci144",
            "protocol": "5fold_x_3seeds_cv",
            "model": model_name,
            "n_fits": len(sub),
            "train_rows": 800,
            "val_rows": 160,
            "test_rows": 200,
            "n_features": 20,
            "test_bad_rate": round(float(y.mean()), 6),
            "val_ap_mean": round(float(sub["val_ap"].mean()), 6),
            "test_roc_auc_mean": round(auc_m, 6),
            "test_roc_auc_sd": round(auc_sd, 6),
            "test_roc_auc_ci95_lo": None,
            "test_roc_auc_ci95_hi": None,
            "test_roc_auc_min": round(float(sub["test_roc_auc"].min()), 6),
            "test_roc_auc_max": round(float(sub["test_roc_auc"].max()), 6),
            "test_ap_mean": round(ap_m, 6),
            "test_ap_sd": round(ap_sd, 6),
            "test_ap_ci95_lo": None,
            "test_ap_ci95_hi": None,
            "threshold_mean": round(float(sub["threshold"].mean()), 6),
            "test_precision_mean": round(float(sub["test_precision"].mean()), 6),
            "test_recall_mean": round(float(sub["test_recall"].mean()), 6),
            "test_f1_mean": round(f1_m, 6),
            "test_f1_sd": round(f1_sd, 6),
            "test_brier_mean": round(float(sub["test_brier"].mean()), 6),
            "test_log_loss_mean": round(float(sub["test_log_loss"].mean()), 6),
        })
    metrics_df = pd.DataFrame(summary_rows)
    metrics_df.to_csv(out_dir / "metrics.csv", index=False)

    manifest = {
        "dataset_id": "german_uci144",
        "source_path": str(source_path.relative_to(ROOT)).replace("\\", "/"),
        "source_sha256": file_sha256(source_path),
        "matches_cheon_german_raw_csv": matches_cheon_raw,
        "protocol": "5fold_x_3seeds_cv",
        "note": "Repeated 5-fold CV over 1,000 rows shares profiles across seeds; SD and min-max range are descriptive (matching T7-01 convention).",
        "seeds": list(GERMAN_CV_SEEDS),
        "folds_per_seed": GERMAN_CV_FOLDS,
        "n_raw_features": 20,
        "numeric_features": GERMAN_NUM_COLS,
        "categorical_features": GERMAN_CAT_COLS,
        "label_encoding": {"good": 0, "bad": 1, "raw_good": 1, "raw_bad": 2},
        "bad_rate_overall": round(float(y.mean()), 6),
        "tuned_hyperparameters": tuned,
        "models_saved_seed": PRIMARY_SEED,
        "models_sha256": {
            m: file_sha256(models_dir / f"{m}_seed{PRIMARY_SEED}.joblib")
            for m in ("LR", "RF", "XGBoost")
        },
    }
    write_json(out_dir / "manifest.json", manifest)
    return runs_df, metrics_df, manifest


def evaluate_taiwan_uci350(out_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    source_path = ROOT / "data" / "raw" / "default of credit card clients.xls"
    frame = load_taiwan(source_path)
    # Use the exact same 70/15/15 split (seed=42) as src/credit_audit/data.py -> taiwan_split.json
    train_val, test = train_test_split(
        frame, test_size=0.15, stratify=frame[TAIWAN_TARGET], random_state=42
    )
    train, val = train_test_split(
        train_val, test_size=15 / 85, stratify=train_val[TAIWAN_TARGET], random_state=42
    )
    cols = list(TAIWAN_FEATURES)
    return evaluate_holdout_multiseed(
        dataset_id="taiwan_uci350",
        X_train=train[cols].copy(),
        y_train=train[TAIWAN_TARGET].to_numpy(dtype=int),
        X_val=val[cols].copy(),
        y_val=val[TAIWAN_TARGET].to_numpy(dtype=int),
        X_test=test[cols].copy(),
        y_test=test[TAIWAN_TARGET].to_numpy(dtype=int),
        source_path=source_path,
        out_dir=out_dir,
        fast_grid=False,
        split_note="Stratified 70/15/15 split (seed=42), matching src/credit_audit/data.py and artifacts/taiwan_split.json.",
    )


def evaluate_givemecredit(out_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    source_path = ROOT / "artifacts/cheon_iclr2025/research/iclr2025/data/givemecredit/givemecredit_raw.csv"
    frame = pd.read_csv(source_path, na_values=["NA", ""])
    if list(frame.columns) != [GMC_TARGET, *GMC_FEATURES] or len(frame) != 150000:
        raise ValueError(f"Unexpected Give Me Some Credit schema/rows: {frame.shape}")

    # Stratified 64/16/20 split (seed=2338), NO test resampling, missing values imputed strictly inside train Pipeline
    train_val, test = train_test_split(
        frame, test_size=0.20, stratify=frame[GMC_TARGET], random_state=PRIMARY_SEED
    )
    train, val = train_test_split(
        train_val, test_size=0.20, stratify=train_val[GMC_TARGET], random_state=PRIMARY_SEED
    )
    return evaluate_holdout_multiseed(
        dataset_id="givemecredit",
        X_train=train[GMC_FEATURES].copy(),
        y_train=train[GMC_TARGET].to_numpy(dtype=int),
        X_val=val[GMC_FEATURES].copy(),
        y_val=val[GMC_TARGET].to_numpy(dtype=int),
        X_test=test[GMC_FEATURES].copy(),
        y_test=test[GMC_TARGET].to_numpy(dtype=int),
        source_path=source_path,
        out_dir=out_dir,
        fast_grid=True,
        split_note="Stratified 64/16/20 split (seed=2338); NO test resampling (fixing Cheon et al. evaluation resampling); median imputation + missingness indicator fit strictly on training rows.",
    )


def build_existing_baseline_rows() -> list[dict]:
    rows = []
    # 1. Existing FICO HELOC T1-01 (7 seeds)
    t1_path = ROOT / "docs/references/model_evaluation_2026-12-10/T1-01_heloc_summary.json"
    if t1_path.exists():
        t1 = json.loads(t1_path.read_text(encoding="utf-8"))
        name_map = {"logreg": "LR", "rf": "RF", "xgb": "XGBoost"}
        for key, label in name_map.items():
            m = t1["models"][key]
            rows.append({
                "dataset_id": "fico_heloc_t1_01 (existing)",
                "protocol": "K05N01_fold5_7seeds",
                "model": label,
                "n_fits": 7,
                "train_rows": int(t1["train_rows"]),
                "val_rows": 0,
                "test_rows": int(t1["test_rows"]),
                "n_features": 43,
                "test_bad_rate": round(623 / 1168, 6),
                "val_ap_mean": None,
                "test_roc_auc_mean": round(float(m["mean_auc"]), 6),
                "test_roc_auc_sd": round(float(m["sd_auc"]), 6),
                "test_roc_auc_ci95_lo": round(float(m["ci95"][0]), 6),
                "test_roc_auc_ci95_hi": round(float(m["ci95"][1]), 6),
                "test_roc_auc_min": None,
                "test_roc_auc_max": None,
                "test_ap_mean": None,
                "test_ap_sd": None,
                "test_ap_ci95_lo": None,
                "test_ap_ci95_hi": None,
                "threshold_mean": None,
                "test_precision_mean": None,
                "test_recall_mean": None,
                "test_f1_mean": None,
                "test_f1_sd": None,
                "test_brier_mean": None,
                "test_log_loss_mean": None,
            })

    # 2. Existing FICO HELOC standard retrain (heloc_standard_v1)
    heloc_std_path = ROOT / "artifacts/heloc_standard_v1/results/metrics.csv"
    if heloc_std_path.exists():
        hdf = pd.read_csv(heloc_std_path)
        name_map = {"LR": "LR", "RF": "RF", "XGB": "XGBoost"}
        val_ap_by_model = {
            r["model"]: float(r["average_precision"])
            for _, r in hdf[hdf["split"] == "validation"].iterrows()
        }
        for _, r in hdf[hdf["split"] == "test"].iterrows():
            rows.append({
                "dataset_id": "fico_heloc_standard_v1 (existing)",
                "protocol": "fixed_split_1seed_retrain",
                "model": name_map.get(r["model"], r["model"]),
                "n_fits": 1,
                "train_rows": 3739,
                "val_rows": 935,
                "test_rows": int(r["rows"]),
                "n_features": 43,
                "test_bad_rate": round(int(r["bad_count"]) / int(r["rows"]), 6),
                "val_ap_mean": round(val_ap_by_model[r["model"]], 6),
                "test_roc_auc_mean": round(float(r["roc_auc"]), 6),
                "test_roc_auc_sd": 0.0,
                "test_roc_auc_ci95_lo": round(float(r["roc_auc_ci_low"]), 6),
                "test_roc_auc_ci95_hi": round(float(r["roc_auc_ci_high"]), 6),
                "test_roc_auc_min": None,
                "test_roc_auc_max": None,
                "test_ap_mean": round(float(r["average_precision"]), 6),
                "test_ap_sd": 0.0,
                "test_ap_ci95_lo": round(float(r["average_precision_ci_low"]), 6),
                "test_ap_ci95_hi": round(float(r["average_precision_ci_high"]), 6),
                "threshold_mean": round(float(r["threshold"]), 6),
                "test_precision_mean": round(float(r["precision"]), 6),
                "test_recall_mean": round(float(r["recall"]), 6),
                "test_f1_mean": round(float(r["f1"]), 6),
                "test_f1_sd": 0.0,
                "test_brier_mean": round(float(r["brier_score"]), 6),
                "test_log_loss_mean": round(float(r["log_loss"]), 6),
            })

    # 3. Existing German Credit Cheon 36-feature T7-01 (15 fits, LR only)
    t7_path = ROOT / "docs/references/model_evaluation_2026-12-10/T7-01_german_summary.json"
    if t7_path.exists():
        t7 = json.loads(t7_path.read_text(encoding="utf-8"))
        rows.append({
            "dataset_id": "german_cheon36_t7_01 (existing)",
            "protocol": "5fold_x_3seeds_cv",
            "model": "LR",
            "n_fits": t7["fits"],
            "train_rows": 800,
            "val_rows": 0,
            "test_rows": 200,
            "n_features": 36,
            "test_bad_rate": 0.3,
            "val_ap_mean": None,
            "test_roc_auc_mean": round(float(t7["roc_auc_mean"]), 6),
            "test_roc_auc_sd": round(float(t7["roc_auc_sd_descriptive"]), 6),
            "test_roc_auc_ci95_lo": None,
            "test_roc_auc_ci95_hi": None,
            "test_roc_auc_min": round(float(t7["roc_auc_range"][0]), 6),
            "test_roc_auc_max": round(float(t7["roc_auc_range"][1]), 6),
            "test_ap_mean": None,
            "test_ap_sd": None,
            "test_ap_ci95_lo": None,
            "test_ap_ci95_hi": None,
            "threshold_mean": None,
            "test_precision_mean": None,
            "test_recall_mean": None,
            "test_f1_mean": None,
            "test_f1_sd": None,
            "test_brier_mean": None,
            "test_log_loss_mean": None,
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", default="2026-12-11", help="Date tag for output directories")
    parser.add_argument("--summarize-only", action="store_true", help="Rebuild combined comparison files from existing per-dataset outputs")
    args = parser.parse_args()

    art_root = ROOT / "artifacts" / f"multidataset_eval_{args.tag}"
    ref_root = ROOT / "docs" / "references" / f"multidataset_eval_{args.tag}"
    art_root.mkdir(parents=True, exist_ok=True)
    ref_root.mkdir(parents=True, exist_ok=True)

    t_start = time.perf_counter()
    all_runs = []
    all_metrics = []
    manifests = {}

    for ds_id, runner in (
        ("german_uci144", evaluate_german_uci144),
        ("taiwan_uci350", evaluate_taiwan_uci350),
        ("givemecredit", evaluate_givemecredit),
    ):
        ds_dir = art_root / ds_id
        if args.summarize_only:
            r_df = pd.read_csv(ds_dir / "runs.csv")
            m_df = pd.read_csv(ds_dir / "metrics.csv")
            man = json.loads((ds_dir / "manifest.json").read_text(encoding="utf-8"))
        else:
            r_df, m_df, man = runner(ds_dir)
        all_runs.append(r_df)
        all_metrics.append(m_df)
        manifests[ds_id] = man

    runs_combined = pd.concat(all_runs, ignore_index=True)
    metrics_new = pd.concat(all_metrics, ignore_index=True)
    existing_rows = build_existing_baseline_rows()
    comparison_all = pd.concat([pd.DataFrame(existing_rows), metrics_new], ignore_index=True)

    # Save clean reference files
    runs_combined.to_csv(ref_root / "runs_new_datasets.csv", index=False)
    metrics_new.to_csv(ref_root / "summary_new_datasets.csv", index=False)
    comparison_all.to_csv(ref_root / "comparison_all_datasets.csv", index=False)

    env_info = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "packages": {p: pkg_version(p) for p in ("numpy", "pandas", "scipy", "scikit-learn", "xgboost", "joblib")},
    }
    overall_summary = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_seconds": round(time.perf_counter() - t_start, 2),
        "scope": "prediction_only_baseline_comparison",
        "environment": env_info,
        "datasets": manifests,
        "new_metrics": metrics_new.to_dict(orient="records"),
        "existing_baselines_included": [r["dataset_id"] for r in existing_rows],
    }
    write_json(ref_root / "summary.json", overall_summary)
    write_json(art_root / "summary.json", overall_summary)

    # Write concise README in docs/references
    readme_lines = [
        f"# Multi-Dataset Prediction Benchmark ({args.tag})",
        "",
        "Prediction-only evaluation of **Logistic Regression (LR)**, **Random Forest (RF)**, and **XGBoost** on three additional datasets, formatted for direct comparison against the existing **FICO HELOC** (`T1-01`, `heloc_standard_v1`) and **German Credit Cheon 36-feature** (`T7-01`) benchmarks.",
        "",
        "## Datasets Evaluated",
        "- `german_uci144`: Official UCI Statlog (German Credit Data, ID 144) raw 20 attributes (`data/raw/german_uci144/german.data`), 5-fold stratified CV × 3 seeds (`2338–2340`, 15 fits/model).",
        "- `taiwan_uci350`: UCI Default of Credit Card Clients (ID 350, `data/raw/default of credit card clients.xls`), stratified 70/15/15 split (`seed=42`), 7 seeds (`2338–2344`).",
        "- `givemecredit`: Give Me Some Credit (`artifacts/cheon_iclr2025/research/iclr2025/data/givemecredit/givemecredit_raw.csv`), stratified 64/16/20 split (`seed=2338`), 7 seeds (`2338–2344`), leak-free imputation with **no test resampling**.",
        "",
        "## Files",
        "- `comparison_all_datasets.csv`: Side-by-side summary of existing baselines + the 3 newly evaluated datasets.",
        "- `summary_new_datasets.csv`: Aggregated metrics (Mean, SD, 95% t-CI / range) for the 3 new datasets.",
        "- `runs_new_datasets.csv`: Per-seed / per-fold metrics for every fit.",
        "- `summary.json`: Full provenance, checksums, selected hyperparameters, and environment metadata.",
        f"- Full artifacts (`.joblib` frozen models & `predictions_seed2338.csv`): `artifacts/multidataset_eval_{args.tag}/`.",
        "",
    ]
    (ref_root / "README.md").write_text("\n".join(readme_lines), encoding="utf-8")
    print(f"\n=== ALL DONE in {overall_summary['elapsed_seconds']}s ===", flush=True)
    print(f"Reference package: {ref_root}", flush=True)
    print(f"Full artifacts:    {art_root}", flush=True)


if __name__ == "__main__":
    main()
