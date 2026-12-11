# Final Locked Prediction Results (`2026-12-11`)

Thư mục này lưu **lượt chạy dự đoán mới nhất và chốt chính thức** cho 4 bộ dữ liệu tín dụng, mỗi bộ đánh giá đồng nhất 3 mô hình (**LR**, **RF**, **XGBoost**) theo cùng quy ước lớp dương `Bad = 1` và ngưỡng khóa theo **Validation F1**:

1. `fico_heloc_standard_v1` — FICO HELOC (43 đặc trưng, `3.739 / 935 / 1.168`)
2. `german_uci144` — Statlog German Credit UCI ID 144 (20 thuộc tính gốc, 5-fold × 3 seed = 15 fits)
3. `taiwan_uci350` — Default of Credit Card Clients UCI ID 350 (23 đặc trưng, `21.000 / 4.500 / 4.500`, 7 seed)
4. `givemecredit` — Give Me Some Credit (10 đặc trưng, `96.000 / 24.000 / 30.000`, 7 seed, tập test sạch không resample)

## Cấu trúc thư mục

- `FINAL_MANIFEST.json`: Metadata chốt lượt chạy + SHA-256 của toàn bộ tệp trong gói.
- `tables/full_metrics_summary.csv`: Bảng tổng hợp toàn bộ 35 cột metric cho 4 dataset × 3 mô hình (12 dòng).
- `tables/ranking_and_calibration.csv`: Bảng A — Xếp hạng (`ROC-AUC`, `AP`) và hiệu chuẩn (`Brier`, `Log Loss`).
- `tables/classification_and_confusion_matrix.csv`: Bảng B + C — Phân loại theo ngưỡng (`Threshold`, `Precision`, `Recall`, `Specificity`, `F1`, `Accuracy`, `Balanced Acc`, `MCC`, `TN/FP/FN/TP`).
- `tables/all_runs_per_seed_fold.csv`: Chi tiết từng seed/fold của tất cả lượt chạy chốt.
- `datasets/<dataset_id>/`: Gồm `manifest.json`, `metrics.csv`, `runs.csv` (nếu đa seed/fold), `predictions*.csv` và mô hình đóng băng `models/*.joblib` sẵn sàng cho bước SHAP và Blockchain.

## Bảng A — Xếp hạng (ROC-AUC / AP) & Hiệu chuẩn (Brier / Log Loss)

| Dataset | Model | Fits | Val ROC-AUC | Test ROC-AUC (Mean ± SD) | 95% CI / Range | Val AP | Test AP (Mean ± SD) | Brier | Log Loss |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|
| fico_heloc_standard_v1 | LR | 1 | 0.7689 | 0.7871 ± 0.0000 | [0.7605, 0.8125] | 0.7635 | 0.7990 ± 0.0000 | 0.1877 | 0.5569 |
| fico_heloc_standard_v1 | RF | 1 | 0.7652 | 0.7864 ± 0.0000 | [0.7589, 0.8114] | 0.7615 | 0.7981 ± 0.0000 | 0.1895 | 0.5613 |
| fico_heloc_standard_v1 | XGBoost | 1 | 0.7680 | 0.7864 ± 0.0000 | [0.7596, 0.8118] | 0.7667 | 0.7995 ± 0.0000 | 0.1904 | 0.5646 |
| german_uci144 | LR | 15 | 0.7889 | 0.7884 ± 0.0325 | Range [0.7286, 0.8361] | 0.6162 | 0.6195 ± 0.0479 | 0.1641 | 0.4951 |
| german_uci144 | RF | 15 | 0.7919 | 0.7935 ± 0.0344 | Range [0.7154, 0.8419] | 0.6353 | 0.6326 ± 0.0503 | 0.1665 | 0.5022 |
| german_uci144 | XGBoost | 15 | 0.7743 | 0.7757 ± 0.0308 | Range [0.7190, 0.8405] | 0.6048 | 0.6158 ± 0.0553 | 0.1760 | 0.5577 |
| taiwan_uci350 | LR | 7 | 0.7321 | 0.7102 ± 0.0000 | [0.7102, 0.7102] | 0.5241 | 0.5003 ± 0.0000 | 0.1462 | 0.4691 |
| taiwan_uci350 | RF | 7 | 0.7827 | 0.7786 ± 0.0007 | [0.7780, 0.7793] | 0.5694 | 0.5605 ± 0.0007 | 0.1343 | 0.4287 |
| taiwan_uci350 | XGBoost | 7 | 0.7821 | 0.7851 ± 0.0000 | [0.7851, 0.7851] | 0.5663 | 0.5676 ± 0.0000 | 0.1335 | 0.4258 |
| givemecredit | LR | 7 | 0.6911 | 0.6963 ± 0.0000 | [0.6963, 0.6963] | 0.2378 | 0.2302 ± 0.0000 | 0.0577 | 0.2261 |
| givemecredit | RF | 7 | 0.8539 | 0.8626 ± 0.0002 | [0.8624, 0.8628] | 0.3879 | 0.3967 ± 0.0003 | 0.0494 | 0.1797 |
| givemecredit | XGBoost | 7 | 0.8559 | 0.8628 ± 0.0000 | [0.8628, 0.8628] | 0.3879 | 0.3926 ± 0.0000 | 0.0493 | 0.1790 |

## Bảng B — Phân loại theo ngưỡng khóa Validation F1 & Ma trận nhầm lẫn (`seed = 2338`)

| Dataset | Model | Threshold | Precision | Recall | Specificity | F1 (Mean ± SD) | Accuracy | Balanced Acc | MCC | TN / FP / FN / TP |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| fico_heloc_standard_v1 | LR | 0.3864 | 0.6622 | 0.8716 | 0.4917 | 0.7526 ± 0.0000 | 0.6943 | 0.6817 | 0.3963 | 268 / 277 / 80 / 543 |
| fico_heloc_standard_v1 | RF | 0.3255 | 0.6238 | 0.9342 | 0.3560 | 0.7481 ± 0.0000 | 0.6644 | 0.6451 | 0.3611 | 194 / 351 / 41 / 582 |
| fico_heloc_standard_v1 | XGBoost | 0.4325 | 0.6867 | 0.8266 | 0.5688 | 0.7502 ± 0.0000 | 0.7063 | 0.6977 | 0.4115 | 310 / 235 / 108 / 515 |
| german_uci144 | LR | 0.3226 | 0.5349 | 0.6989 | 0.7786 | 0.5963 ± 0.0345 | 0.7100 | 0.6643 | 0.3228 | 109 / 31 / 27 / 33 |
| german_uci144 | RF | 0.3338 | 0.5239 | 0.7022 | 0.8214 | 0.5914 ± 0.0437 | 0.7350 | 0.6774 | 0.3601 | 115 / 25 / 28 / 32 |
| german_uci144 | XGBoost | 0.2082 | 0.4874 | 0.7500 | 0.8286 | 0.5798 ± 0.0426 | 0.7400 | 0.6810 | 0.3694 | 116 / 24 / 28 / 32 |
| taiwan_uci350 | LR | 0.2927 | 0.5500 | 0.4643 | 0.8922 | 0.5035 ± 0.0000 | 0.7976 | 0.6782 | 0.3797 | 3127 / 378 / 533 / 462 |
| taiwan_uci350 | RF | 0.2741 | 0.5166 | 0.5720 | 0.8542 | 0.5427 ± 0.0026 | 0.7902 | 0.7095 | 0.4081 | 2994 / 511 / 433 / 562 |
| taiwan_uci350 | XGBoost | 0.2864 | 0.5489 | 0.5417 | 0.8736 | 0.5453 ± 0.0000 | 0.8002 | 0.7077 | 0.4173 | 3062 / 443 / 456 / 539 |
| givemecredit | LR | 0.1287 | 0.3184 | 0.3012 | 0.9538 | 0.3096 ± 0.0000 | 0.9102 | 0.6275 | 0.2617 | 26702 / 1293 / 1401 / 604 |
| givemecredit | RF | 0.2260 | 0.4250 | 0.4510 | 0.9523 | 0.4375 ± 0.0028 | 0.9203 | 0.7128 | 0.4007 | 26659 / 1336 / 1056 / 949 |
| givemecredit | XGBoost | 0.2229 | 0.4173 | 0.4668 | 0.9533 | 0.4407 ± 0.0000 | 0.9208 | 0.7101 | 0.3989 | 26688 / 1307 / 1069 / 936 |
