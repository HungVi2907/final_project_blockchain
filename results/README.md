# Results & Reproducible Evidence (`SCFF27`)

- **Latest Git Commit**: `0ec71cc1dcff90d60971920db385ee90518232d9`
- **Pinned `config.yaml` SHA-256**: `858dd4800992ea99800e3d75b36b371684cb21d0e05cea8ccd25076853ec179f`
- **Author Benchmark Commit (`ustunb/responsiveness`)**: `4c68c73b34eef7c5e38847274048cb3ab66d702c`

## 1. Directory Layout

### Phase A — Milestone G1 (`E1`, `E2`, Pilot `RQ1`)
- `raw/` (`E1`): `103` per-run / per-episode raw evidence files (`T1-01`, `T1-02`, `T2-01`, `T5-01`, `T5-02`, `T6`, `HELOC_standard_v1`).
- `rashomon_set.csv`, `rashomon_set_dedup.csv`, `rashomon_summary.json` (`E2`): Empirical Rashomon set $R(\varepsilon)$ across $\varepsilon \in \{0.005, 0.01, 0.02\}$ (`30 / 72 / 106` deduplicated models).
- `pilot_rq1_3models.json`, `pilot_rq1_disagreement.csv`: Pilot `RQ1` top-4 disagreement on the 3 locked baseline models.

### Phase B — Milestone G2 (`E3 / RQ1`, `E4 / RQ2`, LNNS Figures) — FROZEN
- `phase_b_g2_frozen/` & `PHASE_B_G2_MANIFEST.json`: Self-contained frozen G2 package (`16` SHA-256 verified files).
- `e3_shap_audit.json`, `e3_rq1_summary.json`, `e3_rq1_pairwise.csv`, `e3_rq1_per_applicant.csv`.
- `e4_rq2_summary.json`, `e4_rq2_background_sensitivity.csv`, `e4_rq2_biased_background.csv`, `e4_rq2_rerun_variance.csv`.

### Phase C — Milestone G3 (`E5 / RQ3`, `E6 / Gas Hardforks`, `E7 / German Credit`) — FROZEN
- `phase_c_g3_frozen/` & `PHASE_C_G3_MANIFEST.json`: Self-contained frozen G3 package (`14` SHA-256 verified files).
- `e5_rq3_summary.json`, `e5_rq3_threat_reduction.csv`, `e5_rq3_bg_audit.csv`: Pre-commitment threat reduction & off-chain background audit detectability.
- `e6_gas_summary.json`, `e6_gas_cancun_vs_amsterdam.csv`: Anvil gas study under Cancun vs. Amsterdam (EIP-8037) & Merkle batch sizes `{1, 16, 128, 1024}`.
- `e7_german_rq1_summary.json`, `e7_german_rq1_pairwise.csv`: Secondary dataset generalization (`german_uci144`, 20 raw attributes).
- `figures/`: Camera-ready Springer LNNS figures for Phases B & C (`.pdf` & 300-DPI `.png`).

### Extension `E8` — Multi-Dataset Generalization (`RQ1` + `RQ2` across `german_uci144`, `taiwan_uci350`, `givemecredit` via Modal)
- `e8_multidataset_rq1_rq2_summary.json`: Full JSON summary of `RQ2` for German Credit and `RQ1 + RQ2` (72-model grids, 100% denied cohorts) for Taiwan Credit and Give Me Some Credit.
- `e8_multidataset_rq1_summary.csv`, `e8_multidataset_rq2_summary.csv`: Flat summary tables for `RQ1` (`eps = 0.01, 0.02`) and `RQ2` TV-budget displacement rates.

## 2. Exact Commands to Reproduce Each Stage

# Extension E8 (Parallel on Modal: 3x 8-vCPU containers)
modal run scripts/modal_run_e8.py
```powershell
# Phase A (Milestone G1)
.\.venv\Scripts\python.exe scripts\run_phase_a_e1_and_datacard.py
.\.venv\Scripts\python.exe scripts\build_rashomon_set.py
.\.venv\Scripts\python.exe scripts\run_pilot_rq1.py

# Phase B (Milestone G2)
.\.venv\Scripts\python.exe scripts\compute_rashomon_shap.py
.\.venv\Scripts\python.exe scripts\run_e3_rq1_analysis.py
.\.venv\Scripts\python.exe scripts\run_e4_rq2.py
.\tmp\report_pdf_env\Scripts\python.exe scripts\build_phase_b_figures.py
.\.venv\Scripts\python.exe scripts\package_phase_b_g2.py

# Phase C (Milestone G3)
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\run_e5_rq3_threat_audit.py
.\.venv\Scripts\python.exe scripts\run_e6_gas_hardforks.py
.\.venv\Scripts\python.exe scripts\run_e7_german_rq1.py
.\tmp\report_pdf_env\Scripts\python.exe scripts\build_phase_c_figures.py
.\.venv\Scripts\python.exe scripts\package_phase_c_g3.py
# Extension E8 (Parallel on Modal: 3x 8-vCPU containers)
modal run scripts/modal_run_e8.py
```
