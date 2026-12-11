# Multi-Dataset Prediction Benchmark (2026-12-11)

Prediction-only evaluation of **Logistic Regression (LR)**, **Random Forest (RF)**, and **XGBoost** on three additional datasets, formatted for direct comparison against the existing **FICO HELOC** (`T1-01`, `heloc_standard_v1`) and **German Credit Cheon 36-feature** (`T7-01`) benchmarks.

## Datasets Evaluated
- `german_uci144`: Official UCI Statlog (German Credit Data, ID 144) raw 20 attributes (`data/raw/german_uci144/german.data`), 5-fold stratified CV × 3 seeds (`2338–2340`, 15 fits/model).
- `taiwan_uci350`: UCI Default of Credit Card Clients (ID 350, `data/raw/default of credit card clients.xls`), stratified 70/15/15 split (`seed=42`), 7 seeds (`2338–2344`).
- `givemecredit`: Give Me Some Credit (`artifacts/cheon_iclr2025/research/iclr2025/data/givemecredit/givemecredit_raw.csv`), stratified 64/16/20 split (`seed=2338`), 7 seeds (`2338–2344`), leak-free imputation with **no test resampling**.

## Files
- `comparison_all_datasets.csv`: Side-by-side summary of existing baselines + the 3 newly evaluated datasets.
- `summary_new_datasets.csv`: Aggregated metrics (Mean, SD, 95% t-CI / range) for the 3 new datasets.
- `runs_new_datasets.csv`: Per-seed / per-fold metrics for every fit.
- `summary.json`: Full provenance, checksums, selected hyperparameters, and environment metadata.
- Full artifacts (`.joblib` frozen models & `predictions_seed2338.csv`): `artifacts/multidataset_eval_2026-12-11/`.
