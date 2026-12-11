# Results & Raw Episode Evidence (`SCFF27`)

- **Base Git Commit**: `5e649672d197f834a4826d057103ccd662df8e6f`
- **Pinned `config.yaml` SHA-256**: `858dd4800992ea99800e3d75b36b371684cb21d0e05cea8ccd25076853ec179f`
- **Author Benchmark Commit (`ustunb/responsiveness`)**: `4c68c73b34eef7c5e38847274048cb3ab66d702c`

## 1. Directory Layout

- `raw/` (`E1`): Complete per-seed, per-fold, per-trial, and per-transaction raw evidence (`103` files indexed with SHA-256 in `raw/raw_manifest.json`):
  - `raw/T1-01_and_T7-01_model_evaluation/` & `raw/T1-01_per_seed_json/`: Per-seed ROC-AUC runs (`2338–2344`) for LR, RF, XGBoost on FICO HELOC (`n=1,168` test) and 15 CV runs on German Credit.
  - `raw/HELOC_standard_v1/`: Per-fold CV grids (`cv_LR.csv`, `cv_RF.csv`, `cv_XGB.csv`), per-profile predictions (`predictions.csv`), and test metrics (`metrics.csv`) for the Rashomon baseline table.
  - `raw/T2-01_shap_sensitivity/`: All 800 SHAP explanation rows, background positions, and top-5 overlap records.
  - `raw/T1-02_paired_integrity/`: All 5 seed folders (`2338–2342`) with `trials.csv` and `registrations.csv` (sanity-check evidence for `200/200` vs `0/200`).
  - `raw/T5-01_anvil_gas/`, `raw/T5-02_sepolia_latency/`, `raw/T6_sepolia_e2e/`: Anvil and Sepolia transaction journals and receipts.
- `rashomon_set.csv` & `rashomon_summary.json` (`E2`): Empirical Rashomon set $R(\varepsilon)$ across $\varepsilon \in \{0.005, 0.01, 0.02\}$ on FICO HELOC.
- `pilot_rq1_3models.json` & `pilot_rq1_disagreement.csv` (`Task A4`): Top-4 SHAP denial-reason disagreement across the locked `LR`, `RF`, and `XGBoost` models on the `1,168` HELOC test profiles.

## 2. Exact Commands to Reproduce Each Table / Experiment

Run from the repository root using `.venv`:

```powershell
# 1. Rebuild raw episode bundle & HELOC data card (E1 + Task A2)
.\.venv\Scripts\python.exe scripts\run_phase_a_e1_and_datacard.py

# 2. Reproduce HELOC 7-seed benchmark (T1-01) and German Credit 15-fit check (T7-01)
.\.venv\Scripts\python.exe scripts\heloc_training.py --output artifacts\rerun_t1_01
.\.venv\Scripts\python.exe scripts\german_credit_robustness.py --output artifacts\rerun_t7_01

# 3. Reproduce HELOC standard split retraining (Table 2 / Week 5 Table 5)
.\.venv\Scripts\python.exe scripts\train_heloc_standard.py --bundle artifacts\SuperBells_HELOC_XAI.zip --output artifacts\rerun_heloc_standard

# 4. Reproduce LR SHAP background sensitivity (T2-01)
.\.venv\Scripts\python.exe scripts\heloc_shap_sensitivity.py --output artifacts\rerun_t2_01

# 5. Build Empirical Rashomon Set R(epsilon) on HELOC (E2 / Task A3)
.\.venv\Scripts\python.exe scripts\build_rashomon_set.py

# 6. Run Pilot RQ1 Top-4 Denial-Reason Disagreement on locked LR/RF/XGB (Task A4)
.\.venv\Scripts\python.exe scripts\run_pilot_rq1.py
```
