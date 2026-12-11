"""Task A3 (E2) — Build the Empirical Rashomon Set R(epsilon) on FICO HELOC.

Trains a diverse pool of distinct LR, RF, and XGBoost models on the locked
HELOC training split (3,739 rows), selects classification thresholds strictly by
maximizing Validation F1 on the 935 validation rows, and identifies the
empirical Rashomon sets R(epsilon) = {m : Val_AP(m) >= best_val_ap - epsilon}
for epsilon in {0.005, 0.01, 0.02}.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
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
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

ROOT = Path(__file__).resolve().parents[1]
HELOC_DIR = ROOT / "artifacts" / "heloc_standard_v1"
RESULTS_DIR = ROOT / "results"
MODELS_OUT = ROOT / "artifacts" / "rashomon_models"
EPSILONS = (0.005, 0.01, 0.02)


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


def eval_split(y_true: np.ndarray, probs: np.ndarray, thr: float) -> dict[str, float]:
    preds = (probs >= thr).astype(int)
    p_clip = np.clip(probs, 1e-15, 1.0 - 1e-15)
    return {
        "ap": float(average_precision_score(y_true, probs)),
        "roc_auc": float(roc_auc_score(y_true, probs)),
        "f1": float(f1_score(y_true, preds, zero_division=0)),
        "precision": float(precision_score(y_true, preds, zero_division=0)),
        "recall": float(recall_score(y_true, preds, zero_division=0)),
        "brier": float(brier_score_loss(y_true, probs)),
        "log_loss": float(log_loss(y_true, p_clip)),
        "denied_count": int(preds.sum()),
    }


def build_candidates() -> list[tuple[str, str, int, dict, object]]:
    candidates = []

    # 1. Distinct Logistic Regression regularizations (strictly convex per penalty/C -> distinct fits)
    for c_val in (0.005, 0.01, 0.02, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0):
        model_id = f"LR_l2_C{str(c_val).replace('.', 'p')}_s2338"
        pipe = Pipeline([
            ("scale", StandardScaler()),
            ("model", LogisticRegression(C=c_val, penalty="l2", solver="lbfgs", max_iter=3000, random_state=2338)),
        ])
        candidates.append((model_id, "LR", 2338, {"penalty": "l2", "C": c_val}, pipe))

    for c_val in (0.05, 0.1, 0.2, 0.5, 1.0, 2.0):
        model_id = f"LR_l1_C{str(c_val).replace('.', 'p')}_s2338"
        pipe = Pipeline([
            ("scale", StandardScaler()),
            ("model", LogisticRegression(C=c_val, penalty="l1", solver="saga", max_iter=5000, random_state=2338)),
        ])
        candidates.append((model_id, "LR", 2338, {"penalty": "l1", "C": c_val}, pipe))

    for c_val in (0.05, 0.1, 0.25, 0.5, 1.0):
        model_id = f"LR_enet_C{str(c_val).replace('.', 'p')}_s2338"
        pipe = Pipeline([
            ("scale", StandardScaler()),
            ("model", LogisticRegression(C=c_val, penalty="elasticnet", l1_ratio=0.5, solver="saga", max_iter=5000, random_state=2338)),
        ])
        candidates.append((model_id, "LR", 2338, {"penalty": "elasticnet", "l1_ratio": 0.5, "C": c_val}, pipe))

    # 2. Random Forest across depth, leaf size, and seeds
    for depth in (6, 8, 12, 16, None):
        for leaf in (4, 8, 16):
            for seed in (2338, 2339, 2340):
                d_str = "none" if depth is None else str(depth)
                model_id = f"RF_d{d_str}_l{leaf}_s{seed}"
                clf = RandomForestClassifier(
                    n_estimators=250,
                    max_depth=depth,
                    min_samples_leaf=leaf,
                    random_state=seed,
                    n_jobs=-1,
                )
                candidates.append((model_id, "RF", seed, {"n_estimators": 250, "max_depth": depth, "min_samples_leaf": leaf}, clf))

    # 3. XGBoost across depth, learning rate, trees, and subsampling seeds
    for depth in (2, 3, 4):
        for lr in (0.03, 0.05, 0.1):
            for n_est in (100, 250):
                for seed in (2338, 2339, 2340):
                    lr_str = str(lr).replace(".", "p")
                    model_id = f"XGB_d{depth}_lr{lr_str}_n{n_est}_sub0p8_s{seed}"
                    clf = XGBClassifier(
                        max_depth=depth,
                        learning_rate=lr,
                        n_estimators=n_est,
                        subsample=0.8,
                        colsample_bytree=0.9,
                        random_state=seed,
                        n_jobs=-1,
                        tree_method="hist",
                        eval_metric="logloss",
                    )
                    candidates.append((
                        model_id,
                        "XGBoost",
                        seed,
                        {"max_depth": depth, "learning_rate": lr, "n_estimators": n_est, "subsample": 0.8, "colsample_bytree": 0.9},
                        clf,
                    ))

    return candidates


def main() -> None:
    t0 = time.perf_counter()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    if MODELS_OUT.exists():
        shutil.rmtree(MODELS_OUT)
    MODELS_OUT.mkdir(parents=True, exist_ok=True)

    man = json.loads((HELOC_DIR / "manifest.json").read_text(encoding="utf-8"))
    features: list[str] = man["feature_order"]
    for rel in ("data/train.csv", "data/validation.csv", "data/test.csv"):
        if file_sha256(HELOC_DIR / rel) != man["sha256"][rel]:
            raise ValueError(f"Checksum mismatch on {rel}")

    train_df = pd.read_csv(HELOC_DIR / "data/train.csv")
    val_df = pd.read_csv(HELOC_DIR / "data/validation.csv")
    test_df = pd.read_csv(HELOC_DIR / "data/test.csv")

    X_tr, y_tr = train_df[features], train_df["label"].to_numpy(dtype=int)
    X_val, y_val = val_df[features], val_df["label"].to_numpy(dtype=int)
    X_te, y_te = test_df[features], test_df["label"].to_numpy(dtype=int)

    rows = []
    fitted_objects: dict[str, object] = {}
    test_pred_binary: dict[str, np.ndarray] = {}
    test_pred_prob: dict[str, np.ndarray] = {}

    # First evaluate the 3 locked anchor models from heloc_standard_v1
    anchor_specs = [
        ("LR_locked_anchor", "LR", HELOC_DIR / "models/LR.joblib", {"anchor": "heloc_standard_v1_LR"}),
        ("RF_locked_anchor", "RF", HELOC_DIR / "models/RF.joblib", {"anchor": "heloc_standard_v1_RF"}),
        ("XGB_locked_anchor", "XGBoost", HELOC_DIR / "models/XGB.joblib", {"anchor": "heloc_standard_v1_XGB"}),
    ]
    for model_id, family, mpath, pdict in anchor_specs:
        obj = joblib.load(mpath)
        val_p = obj.predict_proba(X_val)[:, 1]
        te_p = obj.predict_proba(X_te)[:, 1]
        thr = choose_threshold_f1(y_val, val_p)
        vm = eval_split(y_val, val_p, thr)
        tm = eval_split(y_te, te_p, thr)
        fitted_objects[model_id] = obj
        test_pred_binary[model_id] = (te_p >= thr).astype(np.int8)
        test_pred_prob[model_id] = te_p.astype(np.float32)
        rows.append({
            "model_id": model_id,
            "family": family,
            "is_locked_anchor": True,
            "seed": 2338,
            "params_json": json.dumps(pdict, separators=(",", ":")),
            "threshold": round(thr, 6),
            "val_ap": round(vm["ap"], 6),
            "val_roc_auc": round(vm["roc_auc"], 6),
            "val_f1": round(vm["f1"], 6),
            "test_ap": round(tm["ap"], 6),
            "test_roc_auc": round(tm["roc_auc"], 6),
            "test_f1": round(tm["f1"], 6),
            "test_precision": round(tm["precision"], 6),
            "test_recall": round(tm["recall"], 6),
            "test_brier": round(tm["brier"], 6),
            "test_log_loss": round(tm["log_loss"], 6),
            "test_denied_count": tm["denied_count"],
        })

    # Fit and evaluate swept candidate pool
    candidates = build_candidates()
    for model_id, family, seed, pdict, estimator in candidates:
        estimator.fit(X_tr, y_tr)
        val_p = estimator.predict_proba(X_val)[:, 1]
        te_p = estimator.predict_proba(X_te)[:, 1]
        thr = choose_threshold_f1(y_val, val_p)
        vm = eval_split(y_val, val_p, thr)
        tm = eval_split(y_te, te_p, thr)
        fitted_objects[model_id] = estimator
        test_pred_binary[model_id] = (te_p >= thr).astype(np.int8)
        test_pred_prob[model_id] = te_p.astype(np.float32)
        rows.append({
            "model_id": model_id,
            "family": family,
            "is_locked_anchor": False,
            "seed": seed,
            "params_json": json.dumps(pdict, separators=(",", ":")),
            "threshold": round(thr, 6),
            "val_ap": round(vm["ap"], 6),
            "val_roc_auc": round(vm["roc_auc"], 6),
            "val_f1": round(vm["f1"], 6),
            "test_ap": round(tm["ap"], 6),
            "test_roc_auc": round(tm["roc_auc"], 6),
            "test_f1": round(tm["f1"], 6),
            "test_precision": round(tm["precision"], 6),
            "test_recall": round(tm["recall"], 6),
            "test_brier": round(tm["brier"], 6),
            "test_log_loss": round(tm["log_loss"], 6),
            "test_denied_count": tm["denied_count"],
        })

    df = pd.DataFrame(rows).sort_values("val_ap", ascending=False).reset_index(drop=True)
    best_val_ap = float(df["val_ap"].max())
    best_model_id = str(df.iloc[0]["model_id"])
    df["gap_from_best_val_ap"] = (best_val_ap - df["val_ap"]).round(6)
    for eps in EPSILONS:
        col = f"in_rashomon_{int(round(eps * 1000)):03d}"
        df[col] = df["val_ap"] >= (best_val_ap - eps - 1e-12)

    df.to_csv(RESULTS_DIR / "rashomon_set.csv", index=False)

    # Save all models inside R(0.02) for Phase B (E3 / RQ1)
    r020_ids = df[df["in_rashomon_020"]]["model_id"].tolist()
    for mid in r020_ids:
        joblib.dump(fitted_objects[mid], MODELS_OUT / f"{mid}.joblib")

    np.savez_compressed(
        MODELS_OUT / "test_predictions_r020.npz",
        model_ids=np.array(r020_ids),
        source_position=test_df["source_position"].to_numpy(dtype=np.int32),
        y_true_bad=y_te.astype(np.int8),
        predicted_bad=np.vstack([test_pred_binary[mid] for mid in r020_ids]),
        prob_bad=np.vstack([test_pred_prob[mid] for mid in r020_ids]),
    )

    eps_summaries = {}
    for eps in EPSILONS:
        col = f"in_rashomon_{int(round(eps * 1000)):03d}"
        sub = df[df[col]]
        mids = sub["model_id"].tolist()
        dec_mat = np.vstack([test_pred_binary[mid] for mid in mids])
        denied_any = int((dec_mat.max(axis=0) == 1).sum())
        denied_all = int((dec_mat.min(axis=0) == 1).sum())
        approved_all = int((dec_mat.max(axis=0) == 0).sum())
        ambiguous = int(len(y_te) - denied_all - approved_all)

        eps_summaries[str(eps)] = {
            "epsilon": eps,
            "total_models": int(len(sub)),
            "by_family": {fam: int((sub["family"] == fam).sum()) for fam in ("LR", "RF", "XGBoost")},
            "includes_all_3_locked_anchors": bool(sub["is_locked_anchor"].sum() == 3),
            "val_ap_range": [round(float(sub["val_ap"].min()), 6), round(float(sub["val_ap"].max()), 6)],
            "test_ap_range": [round(float(sub["test_ap"].min()), 6), round(float(sub["test_ap"].max()), 6)],
            "test_ap_mean": round(float(sub["test_ap"].mean()), 6),
            "test_roc_auc_range": [round(float(sub["test_roc_auc"].min()), 6), round(float(sub["test_roc_auc"].max()), 6)],
            "test_roc_auc_mean": round(float(sub["test_roc_auc"].mean()), 6),
            "predictive_multiplicity_test": {
                "denied_by_at_least_one": denied_any,
                "unanimously_denied": denied_all,
                "unanimously_approved": approved_all,
                "decision_ambiguity_count": ambiguous,
                "decision_ambiguity_rate": round(ambiguous / len(y_te), 4),
            },
        }

    summary = {
        "experiment": "Task_A3_E2_Empirical_Rashomon_Set",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
        "git_commit": get_git_commit(),
        "config_sha256": file_sha256(ROOT / "config.yaml"),
        "candidate_pool_size": len(df),
        "candidate_by_family": {fam: int((df["family"] == fam).sum()) for fam in ("LR", "RF", "XGBoost")},
        "best_val_ap_model": best_model_id,
        "best_val_ap": round(best_val_ap, 6),
        "rashomon_sets": eps_summaries,
        "saved_r020_models_dir": "artifacts/rashomon_models",
        "saved_r020_models_count": len(r020_ids),
    }
    (RESULTS_DIR / "rashomon_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
