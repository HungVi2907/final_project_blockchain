# Results & Reproducible Evidence (`SCFF27`)

- **Latest Git Commit**: `f9dec7f63b7b0af5cfa825124b5344b9b97a6ffb`
- **Pinned `config.yaml` SHA-256**: `858dd4800992ea99800e3d75b36b371684cb21d0e05cea8ccd25076853ec179f`
- **Author Benchmark Commit (`ustunb/responsiveness`)**: `4c68c73b34eef7c5e38847274048cb3ab66d702c`

## 1. Directory Layout

### Phase A — Milestone G1 (`E1`, `E2`, Pilot `RQ1`)
- `raw/` (`E1`): `103` per-run / per-episode raw evidence files (`T1-01`, `T1-02`, `T2-01`, `T5-01`, `T5-02`, `T6`, `HELOC_standard_v1`) indexed in `raw/raw_manifest.json`.
- `rashomon_set.csv`, `rashomon_set_dedup.csv`, `rashomon_summary.json` (`E2`): Empirical Rashomon set $R(\varepsilon)$ across $\varepsilon \in \{0.005, 0.01, 0.02\}$ (`30 / 72 / 106` deduplicated models).
- `pilot_rq1_3models.json`, `pilot_rq1_disagreement.csv`: Pilot `RQ1` top-4 disagreement on the 3 locked baseline models (`LR`, `RF`, `XGBoost`).

### Phase B — Milestone G2 (`E3 / RQ1`, `E4 / RQ2`, LNNS Figures) — FROZEN
- `phase_b_g2_frozen/` & `PHASE_B_G2_MANIFEST.json`: Self-contained frozen G2 package (`16` SHA-256 verified files).
- `e3_shap_audit.json`: Additivity audit for all `106 / 106` cached SHAP matrices (`artifacts/rashomon_shap/`).
- `e3_rq1_summary.json`, `e3_rq1_pairwise.csv`, `e3_rq1_per_applicant.csv` (`E3 / RQ1`): Full Rashomon disagreement (43 features & 14 raw concepts + matched-denial-rate control).
- `e4_rq2_summary.json`, `e4_rq2_background_sensitivity.csv`, `e4_rq2_biased_background.csv`, `e4_rq2_rerun_variance.csv` (`E4 / RQ2`): Natural background sensitivity, stochastic rerun variance, and stealthily biased background attack (uncommitted vs. pre-committed).
- `figures/`: Camera-ready Springer LNNS figures (`fig_rq1_rashomon_disagreement`, `fig_rq1_pairwise_jaccard`, `fig_rq2_background_and_attack` in `.pdf` & 300-DPI `.png`).

## 2. Exact Commands to Reproduce Each Stage

Run from the repository root:

```powershell
# Phase A (Milestone G1)
.\.venv\Scripts\python.exe scripts\run_phase_a_e1_and_datacard.py
.\.venv\Scripts\python.exe scripts\build_rashomon_set.py
.\.venv\Scripts\python.exe scripts\run_pilot_rq1.py

# Phase B (Milestone G2: E3/RQ1, E4/RQ2, LNNS Figures, Frozen Package)
.\.venv\Scripts\python.exe scripts\compute_rashomon_shap.py
.\.venv\Scripts\python.exe scripts\run_e3_rq1_analysis.py
.\.venv\Scripts\python.exe scripts\run_e4_rq2.py
.\tmp\report_pdf_env\Scripts\python.exe scripts\build_phase_b_figures.py
.\.venv\Scripts\python.exe scripts\package_phase_b_g2.py
```
