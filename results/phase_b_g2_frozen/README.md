# Milestone G2 — Phase B Frozen Results Package (`RQ1` & `RQ2`)

- **Status**: `PHASE_B_G2_FROZEN`
- **Frozen UTC**: `2026-12-11T12:54:34.676183+00:00`
- **Git Commit**: `f9dec7f63b7b0af5cfa825124b5344b9b97a6ffb`
- **Pinned `config.yaml` SHA-256**: `858dd4800992ea99800e3d75b36b371684cb21d0e05cea8ccd25076853ec179f`
- **Fixed 100-row SHAP Background SHA-256**: `05c8f531a2522929557f257bc0f9a8022c91ecbf3431bdbc75124baab2ad813f`
- **SHAP Additivity Audit**: `106 / 106` deduplicated `R(0.02)` models passed (`all_passed_additivity_1e4 = True`)

## 1. Headline Findings — `RQ1` (`E3`: Rashomon Disagreement on FICO HELOC)

| Rashomon Set | Models | Ambiguity (Val-F1) | Ambiguity (Matched Rate) | 43-Feat Top-4 Diff / #1 Diff | 14-Concept Top-4 Diff / #1 Diff | Mean / Max Reasons (43-Feat) |
|---|---:|---:|---:|---|---|---|
| `R(0.005)` | 30 | 21.6% | 12.9% | 96.0% / 71.8% | 96.2% / 54.9% | 6.99 / 12 |
| `R(0.01)` | 72 | 25.0% | 15.0% | 97.9% / 72.6% | 97.2% / 56.7% | 7.47 / 13 |
| `R(0.02)` | 106 | 27.5% | 18.2% | 99.2% / 74.5% | 98.6% / 59.2% | 8.09 / 15 |

## 2. Headline Findings — `RQ2` (`E4`: Background Sensitivity & Biased Sampling on Locked XGBoost)

- **Interventional SHAP Background-Linearity Max Error** (`B = 300` real train profiles): `5.44e-07`
- **Natural Background Sensitivity (`n = 750` denied profiles)**:
  - Random (`n=200/100/50/25`): `3.6% / 6.2% / 11.5% / 15.9%` change `top-4` (43 features).
  - Label-skewed: `Good-only (all)` changes `19.9%` (43-feat) / `41.6%` (14-concept); `Bad-only (n=100)` changes `33.8%` (43-feat).
  - Off-manifold `k-means (k=50/100)`: changes `99.9% / 99.3%` of `top-4` sets (`83.3% / 82.0%` `#1` reason flip).
- **Stealthily Biased Background Attack (Real Train Rows Only)**:
  - `delta=0.10`: `ExternalRiskEstimate_geq_80` displaced `45.9%` (uncommitted) vs `29.9%` (pre-committed global, `-16.1 pp`); `NoDelqEver` displaced `28.2%` vs `10.8%` (`-17.5 pp`, `-61.7%` relative).
  - `delta=0.50`: Grouped concept `ExternalRiskEstimate` displaced `71.6%` (highlighting that pre-commitment locks per-applicant shopping and makes the single committed background auditable).

## 3. Contents of `phase_b_g2_frozen/`

- `PHASE_B_G2_MANIFEST.json`: SHA-256 checksums for all frozen files and reproduction scripts.
- `tables/`: 6 CSV tables (`E3` + `E4`).
- `summaries/`: 3 JSON summaries (`e3_shap_audit.json`, `e3_rq1_summary.json`, `e4_rq2_summary.json`).
- `figures/`: 3 camera-ready Springer LNNS figures in both `.pdf` and 300-DPI `.png`.
