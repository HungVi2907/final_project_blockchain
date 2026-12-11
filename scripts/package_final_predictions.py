"""Assemble the locked final prediction benchmark package into `final_prediction_results/`.

Consolidates the 4 finalized dataset runs:
  1. fico_heloc_standard_v1  (from artifacts/heloc_standard_v1)
  2. german_uci144           (from artifacts/multidataset_eval_2026-12-11/german_uci144)
  3. taiwan_uci350           (from artifacts/multidataset_eval_2026-12-11/taiwan_uci350)
  4. givemecredit            (from artifacts/multidataset_eval_2026-12-11/givemecredit)
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import shutil

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, matthews_corrcoef

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "final_prediction_results"
MULTI_SRC = ROOT / "artifacts" / "multidataset_eval_2026-12-11"
HELOC_SRC = ROOT / "artifacts" / "heloc_standard_v1"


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


def copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def cm_metrics_from_counts(tn: int, fp: int, fn: int, tp: int) -> dict[str, float | int]:
    total = tn + fp + fn + tp
    acc = (tp + tn) / total
    tpr = tp / (tp + fn)
    tnr = tn / (tn + fp)
    bal_acc = 0.5 * (tpr + tnr)
    denom = math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    mcc = ((tp * tn) - (fp * fn)) / denom if denom > 0 else 0.0
    return {
        "test_specificity_seed2338": round(tnr, 6),
        "test_accuracy_seed2338": round(acc, 6),
        "test_balanced_accuracy_seed2338": round(bal_acc, 6),
        "test_mcc_seed2338": round(mcc, 6),
        "tn_seed2338": int(tn),
        "fp_seed2338": int(fp),
        "fn_seed2338": int(fn),
        "tp_seed2338": int(tp),
    }


def collect_heloc_rows(ds_out: Path) -> tuple[list[dict], list[dict]]:
    # Copy HELOC standard_v1 files
    for rel in (
        "manifest.json",
        "selection.json",
        "README.md",
        "results/metrics.csv",
        "results/predictions.csv",
        "results/cv_LR.csv",
        "results/cv_RF.csv",
        "results/cv_XGB.csv",
        "models/LR.joblib",
        "models/RF.joblib",
        "models/XGB.joblib",
    ):
        src = HELOC_SRC / rel
        if src.exists():
            dst_rel = rel.replace("results/", "") if rel.startswith("results/") else rel
            copy_file(src, ds_out / dst_rel)

    hdf = pd.read_csv(HELOC_SRC / "results" / "metrics.csv")
    val_map = hdf[hdf["split"] == "validation"].set_index("model")
    test_df = hdf[hdf["split"] == "test"]
    name_map = {"LR": "LR", "RF": "RF", "XGB": "XGBoost"}

    summary_rows = []
    run_rows = []
    for _, r in test_df.iterrows():
        raw_m = r["model"]
        model = name_map.get(raw_m, raw_m)
        v = val_map.loc[raw_m]
        cm_m = cm_metrics_from_counts(int(r["tn"]), int(r["fp"]), int(r["fn"]), int(r["tp"]))
        summary_rows.append({
            "dataset_id": "fico_heloc_standard_v1",
            "protocol": "fixed_split_1seed_retrain",
            "model": model,
            "n_fits": 1,
            "train_rows": 3739,
            "val_rows": 935,
            "test_rows": int(r["rows"]),
            "n_features": 43,
            "test_bad_rate": round(int(r["bad_count"]) / int(r["rows"]), 6),
            "val_roc_auc_mean": round(float(v["roc_auc"]), 6),
            "test_roc_auc_mean": round(float(r["roc_auc"]), 6),
            "test_roc_auc_sd": 0.0,
            "test_roc_auc_ci95_lo": round(float(r["roc_auc_ci_low"]), 6),
            "test_roc_auc_ci95_hi": round(float(r["roc_auc_ci_high"]), 6),
            "test_roc_auc_min": round(float(r["roc_auc"]), 6),
            "test_roc_auc_max": round(float(r["roc_auc"]), 6),
            "val_ap_mean": round(float(v["average_precision"]), 6),
            "test_ap_mean": round(float(r["average_precision"]), 6),
            "test_ap_sd": 0.0,
            "test_ap_ci95_lo": round(float(r["average_precision_ci_low"]), 6),
            "test_ap_ci95_hi": round(float(r["average_precision_ci_high"]), 6),
            "test_brier_mean": round(float(r["brier_score"]), 6),
            "test_log_loss_mean": round(float(r["log_loss"]), 6),
            "threshold_mean": round(float(r["threshold"]), 6),
            "test_precision_mean": round(float(r["precision"]), 6),
            "test_recall_mean": round(float(r["recall"]), 6),
            "test_f1_mean": round(float(r["f1"]), 6),
            "test_f1_sd": 0.0,
            **cm_m,
        })
        run_rows.append({
            "dataset_id": "fico_heloc_standard_v1",
            "protocol": "fixed_split_1seed_retrain",
            "model": model,
            "seed": 2338,
            "fold": 1,
            "train_rows": 3739,
            "val_rows": 935,
            "test_rows": int(r["rows"]),
            "val_roc_auc": float(v["roc_auc"]),
            "val_ap": float(v["average_precision"]),
            "threshold": float(r["threshold"]),
            "test_roc_auc": float(r["roc_auc"]),
            "test_ap": float(r["average_precision"]),
            "test_precision": float(r["precision"]),
            "test_recall": float(r["recall"]),
            "test_f1": float(r["f1"]),
            "test_brier": float(r["brier_score"]),
            "test_log_loss": float(r["log_loss"]),
        })
    return summary_rows, run_rows


def collect_new_dataset_rows(dataset_id: str, ds_out: Path) -> tuple[list[dict], list[dict]]:
    src_dir = MULTI_SRC / dataset_id
    for item in src_dir.rglob("*"):
        if item.is_file():
            copy_file(item, ds_out / item.relative_to(src_dir))

    # Also copy official UCI source manifests where present
    if dataset_id == "german_uci144":
        sm = ROOT / "data" / "raw" / "german_uci144" / "german_uci144_source_manifest.json"
        if sm.exists():
            copy_file(sm, ds_out / "source_manifest.json")
    elif dataset_id == "taiwan_uci350":
        sm = ROOT / "data" / "raw" / "taiwan_source_manifest.json"
        if sm.exists():
            copy_file(sm, ds_out / "source_manifest.json")

    mdf = pd.read_csv(src_dir / "metrics.csv")
    rdf = pd.read_csv(src_dir / "runs.csv")
    pdf = pd.read_csv(src_dir / "predictions_seed2338.csv")
    val_roc_map = rdf.groupby("model")["val_roc_auc"].mean().to_dict()

    summary_rows = []
    for _, r in mdf.iterrows():
        model = r["model"]
        y_true = pdf["y_true_bad"].to_numpy()
        y_pred = pdf[f"{model}_pred_bad"].to_numpy()
        tn, fp, fn, tp = confusion_matrix(y_true, y_pred).ravel()
        cm_m = cm_metrics_from_counts(int(tn), int(fp), int(fn), int(tp))
        summary_rows.append({
            "dataset_id": dataset_id,
            "protocol": r["protocol"],
            "model": model,
            "n_fits": int(r["n_fits"]),
            "train_rows": int(r["train_rows"]),
            "val_rows": int(r["val_rows"]),
            "test_rows": int(r["test_rows"]),
            "n_features": int(r["n_features"]),
            "test_bad_rate": round(float(r["test_bad_rate"]), 6),
            "val_roc_auc_mean": round(float(val_roc_map[model]), 6),
            "test_roc_auc_mean": round(float(r["test_roc_auc_mean"]), 6),
            "test_roc_auc_sd": round(float(r["test_roc_auc_sd"]), 6),
            "test_roc_auc_ci95_lo": None if pd.isna(r["test_roc_auc_ci95_lo"]) else round(float(r["test_roc_auc_ci95_lo"]), 6),
            "test_roc_auc_ci95_hi": None if pd.isna(r["test_roc_auc_ci95_hi"]) else round(float(r["test_roc_auc_ci95_hi"]), 6),
            "test_roc_auc_min": round(float(r["test_roc_auc_min"]), 6),
            "test_roc_auc_max": round(float(r["test_roc_auc_max"]), 6),
            "val_ap_mean": round(float(r["val_ap_mean"]), 6),
            "test_ap_mean": round(float(r["test_ap_mean"]), 6),
            "test_ap_sd": round(float(r["test_ap_sd"]), 6),
            "test_ap_ci95_lo": None if pd.isna(r["test_ap_ci95_lo"]) else round(float(r["test_ap_ci95_lo"]), 6),
            "test_ap_ci95_hi": None if pd.isna(r["test_ap_ci95_hi"]) else round(float(r["test_ap_ci95_hi"]), 6),
            "test_brier_mean": round(float(r["test_brier_mean"]), 6),
            "test_log_loss_mean": round(float(r["test_log_loss_mean"]), 6),
            "threshold_mean": round(float(r["threshold_mean"]), 6),
            "test_precision_mean": round(float(r["test_precision_mean"]), 6),
            "test_recall_mean": round(float(r["test_recall_mean"]), 6),
            "test_f1_mean": round(float(r["test_f1_mean"]), 6),
            "test_f1_sd": round(float(r["test_f1_sd"]), 6),
            **cm_m,
        })

    run_cols = [
        "dataset_id", "protocol", "model", "seed", "fold",
        "train_rows", "val_rows", "test_rows",
        "val_roc_auc", "val_ap", "threshold",
        "test_roc_auc", "test_ap", "test_precision", "test_recall", "test_f1",
        "test_brier", "test_log_loss",
    ]
    return summary_rows, rdf[run_cols].to_dict(orient="records")


def fmt(v, digits=4) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    return f"{v:.{digits}f}"


def build_readme(full_df: pd.DataFrame) -> str:
    lines = [
        "# Final Locked Prediction Results (`2026-12-11`)",
        "",
        "Thư mục này lưu **lượt chạy dự đoán mới nhất và chốt chính thức** cho 4 bộ dữ liệu tín dụng, mỗi bộ đánh giá đồng nhất 3 mô hình (**LR**, **RF**, **XGBoost**) theo cùng quy ước lớp dương `Bad = 1` và ngưỡng khóa theo **Validation F1**:",
        "",
        "1. `fico_heloc_standard_v1` — FICO HELOC (43 đặc trưng, `3.739 / 935 / 1.168`)",
        "2. `german_uci144` — Statlog German Credit UCI ID 144 (20 thuộc tính gốc, 5-fold × 3 seed = 15 fits)",
        "3. `taiwan_uci350` — Default of Credit Card Clients UCI ID 350 (23 đặc trưng, `21.000 / 4.500 / 4.500`, 7 seed)",
        "4. `givemecredit` — Give Me Some Credit (10 đặc trưng, `96.000 / 24.000 / 30.000`, 7 seed, tập test sạch không resample)",
        "",
        "## Cấu trúc thư mục",
        "",
        "- `FINAL_MANIFEST.json`: Metadata chốt lượt chạy + SHA-256 của toàn bộ tệp trong gói.",
        "- `tables/full_metrics_summary.csv`: Bảng tổng hợp toàn bộ 35 cột metric cho 4 dataset × 3 mô hình (12 dòng).",
        "- `tables/ranking_and_calibration.csv`: Bảng A — Xếp hạng (`ROC-AUC`, `AP`) và hiệu chuẩn (`Brier`, `Log Loss`).",
        "- `tables/classification_and_confusion_matrix.csv`: Bảng B + C — Phân loại theo ngưỡng (`Threshold`, `Precision`, `Recall`, `Specificity`, `F1`, `Accuracy`, `Balanced Acc`, `MCC`, `TN/FP/FN/TP`).",
        "- `tables/all_runs_per_seed_fold.csv`: Chi tiết từng seed/fold của tất cả lượt chạy chốt.",
        "- `datasets/<dataset_id>/`: Gồm `manifest.json`, `metrics.csv`, `runs.csv` (nếu đa seed/fold), `predictions*.csv` và mô hình đóng băng `models/*.joblib` sẵn sàng cho bước SHAP và Blockchain.",
        "",
        "## Bảng A — Xếp hạng (ROC-AUC / AP) & Hiệu chuẩn (Brier / Log Loss)",
        "",
        "| Dataset | Model | Fits | Val ROC-AUC | Test ROC-AUC (Mean ± SD) | 95% CI / Range | Val AP | Test AP (Mean ± SD) | Brier | Log Loss |",
        "|---|---|---:|---:|---:|---|---:|---:|---:|---:|",
    ]
    for _, r in full_df.iterrows():
        if pd.notna(r["test_roc_auc_ci95_lo"]):
            interval = f"[{r['test_roc_auc_ci95_lo']:.4f}, {r['test_roc_auc_ci95_hi']:.4f}]"
        else:
            interval = f"Range [{r['test_roc_auc_min']:.4f}, {r['test_roc_auc_max']:.4f}]"
        lines.append(
            f"| {r['dataset_id']} | {r['model']} | {int(r['n_fits'])} | {fmt(r['val_roc_auc_mean'])} | "
            f"{fmt(r['test_roc_auc_mean'])} ± {fmt(r['test_roc_auc_sd'])} | {interval} | "
            f"{fmt(r['val_ap_mean'])} | {fmt(r['test_ap_mean'])} ± {fmt(r['test_ap_sd'])} | "
            f"{fmt(r['test_brier_mean'])} | {fmt(r['test_log_loss_mean'])} |"
        )

    lines.extend([
        "",
        "## Bảng B — Phân loại theo ngưỡng khóa Validation F1 & Ma trận nhầm lẫn (`seed = 2338`)",
        "",
        "| Dataset | Model | Threshold | Precision | Recall | Specificity | F1 (Mean ± SD) | Accuracy | Balanced Acc | MCC | TN / FP / FN / TP |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ])
    for _, r in full_df.iterrows():
        cm_str = f"{int(r['tn_seed2338'])} / {int(r['fp_seed2338'])} / {int(r['fn_seed2338'])} / {int(r['tp_seed2338'])}"
        lines.append(
            f"| {r['dataset_id']} | {r['model']} | {fmt(r['threshold_mean'])} | {fmt(r['test_precision_mean'])} | "
            f"{fmt(r['test_recall_mean'])} | {fmt(r['test_specificity_seed2338'])} | "
            f"{fmt(r['test_f1_mean'])} ± {fmt(r['test_f1_sd'])} | {fmt(r['test_accuracy_seed2338'])} | "
            f"{fmt(r['test_balanced_accuracy_seed2338'])} | {fmt(r['test_mcc_seed2338'])} | {cm_str} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    tables_dir = OUT / "tables"
    ds_root = OUT / "datasets"
    tables_dir.mkdir(parents=True, exist_ok=True)
    ds_root.mkdir(parents=True, exist_ok=True)

    all_summary_rows = []
    all_run_rows = []

    h_sum, h_runs = collect_heloc_rows(ds_root / "fico_heloc_standard_v1")
    all_summary_rows.extend(h_sum)
    all_run_rows.extend(h_runs)

    for ds_id in ("german_uci144", "taiwan_uci350", "givemecredit"):
        s_rows, r_rows = collect_new_dataset_rows(ds_id, ds_root / ds_id)
        all_summary_rows.extend(s_rows)
        all_run_rows.extend(r_rows)

    full_df = pd.DataFrame(all_summary_rows)
    runs_df = pd.DataFrame(all_run_rows)

    full_df.to_csv(tables_dir / "full_metrics_summary.csv", index=False)
    runs_df.to_csv(tables_dir / "all_runs_per_seed_fold.csv", index=False)

    rank_cols = [
        "dataset_id", "protocol", "model", "n_fits", "train_rows", "val_rows", "test_rows",
        "n_features", "test_bad_rate", "val_roc_auc_mean", "test_roc_auc_mean", "test_roc_auc_sd",
        "test_roc_auc_ci95_lo", "test_roc_auc_ci95_hi", "test_roc_auc_min", "test_roc_auc_max",
        "val_ap_mean", "test_ap_mean", "test_ap_sd", "test_ap_ci95_lo", "test_ap_ci95_hi",
        "test_brier_mean", "test_log_loss_mean",
    ]
    cls_cols = [
        "dataset_id", "protocol", "model", "n_fits", "test_rows", "test_bad_rate",
        "threshold_mean", "test_precision_mean", "test_recall_mean", "test_specificity_seed2338",
        "test_f1_mean", "test_f1_sd", "test_accuracy_seed2338", "test_balanced_accuracy_seed2338",
        "test_mcc_seed2338", "tn_seed2338", "fp_seed2338", "fn_seed2338", "tp_seed2338",
    ]
    full_df[rank_cols].to_csv(tables_dir / "ranking_and_calibration.csv", index=False)
    full_df[cls_cols].to_csv(tables_dir / "classification_and_confusion_matrix.csv", index=False)

    (OUT / "README.md").write_text(build_readme(full_df), encoding="utf-8")

    # Compute SHA-256 for every file inside final_prediction_results/
    checksums = {}
    for p in sorted(OUT.rglob("*")):
        if p.is_file() and p.name != "FINAL_MANIFEST.json":
            rel = str(p.relative_to(OUT)).replace("\\", "/")
            checksums[rel] = {
                "sha256": file_sha256(p),
                "bytes": p.stat().st_size,
            }

    manifest = {
        "status": "FINAL_LOCKED_PREDICTION_BENCHMARK",
        "frozen_date": "2026-12-11",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "datasets": [
            "fico_heloc_standard_v1",
            "german_uci144",
            "taiwan_uci350",
            "givemecredit",
        ],
        "models": ["LR", "RF", "XGBoost"],
        "sources": {
            "fico_heloc_standard_v1": "artifacts/heloc_standard_v1",
            "german_uci144": "artifacts/multidataset_eval_2026-12-11/german_uci144",
            "taiwan_uci350": "artifacts/multidataset_eval_2026-12-11/taiwan_uci350",
            "givemecredit": "artifacts/multidataset_eval_2026-12-11/givemecredit",
        },
        "summary_rows": full_df.to_dict(orient="records"),
        "file_count": len(checksums),
        "files": checksums,
    }
    write_json(OUT / "FINAL_MANIFEST.json", manifest)
    print(f"Packaged {len(checksums)} files into {OUT}")


if __name__ == "__main__":
    main()
