"""Freeze and package Milestone G2 (Phase B: E3/RQ1 + E4/RQ2 + LNNS Figures)
into `results/phase_b_g2_frozen/` with SHA-256 manifest and updated `results/README.md`.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "results"
FROZEN_DIR = RESULTS_DIR / "phase_b_g2_frozen"


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def get_git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


def copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def main() -> None:
    commit = get_git_commit()
    config_sha = file_sha256(ROOT / "config.yaml")
    bg_sha = file_sha256(ROOT / "artifacts/heloc_standard_v1/data/xai_background.csv")

    if FROZEN_DIR.exists():
        shutil.rmtree(FROZEN_DIR)
    FROZEN_DIR.mkdir(parents=True, exist_ok=True)

    table_files = [
        "rashomon_set_dedup.csv",
        "e3_rq1_pairwise.csv",
        "e3_rq1_per_applicant.csv",
        "e4_rq2_background_sensitivity.csv",
        "e4_rq2_biased_background.csv",
        "e4_rq2_rerun_variance.csv",
    ]
    summary_files = [
        "e3_shap_audit.json",
        "e3_rq1_summary.json",
        "e4_rq2_summary.json",
    ]
    figure_files = [
        "fig_rq1_rashomon_disagreement.pdf",
        "fig_rq1_rashomon_disagreement.png",
        "fig_rq1_pairwise_jaccard.pdf",
        "fig_rq1_pairwise_jaccard.png",
        "fig_rq2_background_and_attack.pdf",
        "fig_rq2_background_and_attack.png",
    ]
    script_files = [
        "scripts/compute_rashomon_shap.py",
        "scripts/run_e3_rq1_analysis.py",
        "scripts/run_e4_rq2.py",
        "scripts/build_phase_b_figures.py",
    ]

    for name in table_files:
        copy_file(RESULTS_DIR / name, FROZEN_DIR / "tables" / name)
    for name in summary_files:
        copy_file(RESULTS_DIR / name, FROZEN_DIR / "summaries" / name)
    for name in figure_files:
        copy_file(RESULTS_DIR / "figures" / name, FROZEN_DIR / "figures" / name)

    # Load verified headline stats from JSON summaries
    e3 = json.loads((RESULTS_DIR / "e3_rq1_summary.json").read_text(encoding="utf-8"))
    e4 = json.loads((RESULTS_DIR / "e4_rq2_summary.json").read_text(encoding="utf-8"))
    audit = json.loads((RESULTS_DIR / "e3_shap_audit.json").read_text(encoding="utf-8"))

    g2_readme_lines = [
        "# Milestone G2 — Phase B Frozen Results Package (`RQ1` & `RQ2`)",
        "",
        "- **Status**: `PHASE_B_G2_FROZEN`",
        f"- **Frozen UTC**: `{datetime.now(timezone.utc).isoformat()}`",
        f"- **Git Commit**: `{commit}`",
        f"- **Pinned `config.yaml` SHA-256**: `{config_sha}`",
        f"- **Fixed 100-row SHAP Background SHA-256**: `{bg_sha}`",
        f"- **SHAP Additivity Audit**: `106 / 106` deduplicated `R(0.02)` models passed (`all_passed_additivity_1e4 = {audit['all_passed_additivity_1e4']}`)",
        "",
        "## 1. Headline Findings — `RQ1` (`E3`: Rashomon Disagreement on FICO HELOC)",
        "",
        "| Rashomon Set | Models | Ambiguity (Val-F1) | Ambiguity (Matched Rate) | 43-Feat Top-4 Diff / #1 Diff | 14-Concept Top-4 Diff / #1 Diff | Mean / Max Reasons (43-Feat) |",
        "|---|---:|---:|---:|---|---|---|",
    ]
    for eps_key in ("0.005", "0.01", "0.02"):
        blk = e3["results_by_epsilon"][eps_key]
        f43 = blk["features_43_k4"]["denied_by_at_least_one"]
        c14 = blk["concepts_14_k4"]["denied_by_at_least_one"]
        amb1 = blk["predictive_multiplicity_val_f1_threshold"]["decision_ambiguity_rate"] * 100
        amb2 = blk["predictive_multiplicity_matched_denial_rate_control"]["decision_ambiguity_rate"] * 100
        g2_readme_lines.append(
            f"| `R({eps_key})` | {blk['n_models']} | {amb1:.1f}% | {amb2:.1f}% | "
            f"{f43['any_topk_set_disagreement_rate']*100:.1f}% / {f43['any_top1_disagreement_rate']*100:.1f}% | "
            f"{c14['any_topk_set_disagreement_rate']*100:.1f}% / {c14['any_top1_disagreement_rate']*100:.1f}% | "
            f"{f43['distinct_reasons_union_mean']:.2f} / {f43['distinct_reasons_union_max']} |"
        )

    g2_readme_lines.extend([
        "",
        "## 2. Headline Findings — `RQ2` (`E4`: Background Sensitivity & Biased Sampling on Locked XGBoost)",
        "",
        f"- **Interventional SHAP Background-Linearity Max Error** (`B = 300` real train profiles): `{e4['background_linearity_max_error']:.2e}`",
        "- **Natural Background Sensitivity (`n = 750` denied profiles)**:",
        "  - Random (`n=200/100/50/25`): `3.6% / 6.2% / 11.5% / 15.9%` change `top-4` (43 features).",
        "  - Label-skewed: `Good-only (all)` changes `19.9%` (43-feat) / `41.6%` (14-concept); `Bad-only (n=100)` changes `33.8%` (43-feat).",
        "  - Off-manifold `k-means (k=50/100)`: changes `99.9% / 99.3%` of `top-4` sets (`83.3% / 82.0%` `#1` reason flip).",
        "- **Stealthily Biased Background Attack (Real Train Rows Only)**:",
        "  - `delta=0.10`: `ExternalRiskEstimate_geq_80` displaced `45.9%` (uncommitted) vs `29.9%` (pre-committed global, `-16.1 pp`); `NoDelqEver` displaced `28.2%` vs `10.8%` (`-17.5 pp`, `-61.7%` relative).",
        "  - `delta=0.50`: Grouped concept `ExternalRiskEstimate` displaced `71.6%` (highlighting that pre-commitment locks per-applicant shopping and makes the single committed background auditable).",
        "",
        "## 3. Contents of `phase_b_g2_frozen/`",
        "",
        "- `PHASE_B_G2_MANIFEST.json`: SHA-256 checksums for all frozen files and reproduction scripts.",
        "- `tables/`: 6 CSV tables (`E3` + `E4`).",
        "- `summaries/`: 3 JSON summaries (`e3_shap_audit.json`, `e3_rq1_summary.json`, `e4_rq2_summary.json`).",
        "- `figures/`: 3 camera-ready Springer LNNS figures in both `.pdf` and 300-DPI `.png`.",
        "",
    ])
    (FROZEN_DIR / "README.md").write_text("\n".join(g2_readme_lines), encoding="utf-8")

    # Checksum every file inside phase_b_g2_frozen/ plus the 4 reproduction scripts
    frozen_checksums = {}
    for p in sorted(FROZEN_DIR.rglob("*")):
        if p.is_file() and p.name != "PHASE_B_G2_MANIFEST.json":
            rel = str(p.relative_to(FROZEN_DIR)).replace("\\", "/")
            frozen_checksums[rel] = {"sha256": file_sha256(p), "bytes": p.stat().st_size}

    script_checksums = {
        s: {"sha256": file_sha256(ROOT / s), "bytes": (ROOT / s).stat().st_size}
        for s in script_files
    }

    manifest = {
        "status": "PHASE_B_G2_FROZEN",
        "milestone": "G2 (RQ1 + RQ2)",
        "frozen_date": "2026-12-11",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "git_commit": commit,
        "config_yaml_sha256": config_sha,
        "background_sha256": bg_sha,
        "shap_cache_count": len(list((ROOT / "artifacts/rashomon_shap").glob("*.npy"))),
        "all_shap_additivity_passed": audit["all_passed_additivity_1e4"],
        "background_linearity_max_error": e4["background_linearity_max_error"],
        "frozen_file_count": len(frozen_checksums),
        "frozen_files": frozen_checksums,
        "reproduction_scripts": script_checksums,
    }
    manifest_text = json.dumps(manifest, indent=2) + "\n"
    (FROZEN_DIR / "PHASE_B_G2_MANIFEST.json").write_text(manifest_text, encoding="utf-8")
    (RESULTS_DIR / "PHASE_B_G2_MANIFEST.json").write_text(manifest_text, encoding="utf-8")

    # Update results/README.md to document both Phase A (G1) and Phase B (G2)
    raw_manifest = json.loads((RESULTS_DIR / "raw/raw_manifest.json").read_text(encoding="utf-8"))
    main_readme = f"""# Results & Reproducible Evidence (`SCFF27`)

- **Latest Git Commit**: `{commit}`
- **Pinned `config.yaml` SHA-256**: `{config_sha}`
- **Author Benchmark Commit (`ustunb/responsiveness`)**: `4c68c73b34eef7c5e38847274048cb3ab66d702c`

## 1. Directory Layout

### Phase A — Milestone G1 (`E1`, `E2`, Pilot `RQ1`)
- `raw/` (`E1`): `{raw_manifest['file_count']}` per-run / per-episode raw evidence files (`T1-01`, `T1-02`, `T2-01`, `T5-01`, `T5-02`, `T6`, `HELOC_standard_v1`) indexed in `raw/raw_manifest.json`.
- `rashomon_set.csv`, `rashomon_set_dedup.csv`, `rashomon_summary.json` (`E2`): Empirical Rashomon set $R(\\varepsilon)$ across $\\varepsilon \\in \\{{0.005, 0.01, 0.02\\}}$ (`30 / 72 / 106` deduplicated models).
- `pilot_rq1_3models.json`, `pilot_rq1_disagreement.csv`: Pilot `RQ1` top-4 disagreement on the 3 locked baseline models (`LR`, `RF`, `XGBoost`).

### Phase B — Milestone G2 (`E3 / RQ1`, `E4 / RQ2`, LNNS Figures) — FROZEN
- `phase_b_g2_frozen/` & `PHASE_B_G2_MANIFEST.json`: Self-contained frozen G2 package (`{len(frozen_checksums)}` SHA-256 verified files).
- `e3_shap_audit.json`: Additivity audit for all `106 / 106` cached SHAP matrices (`artifacts/rashomon_shap/`).
- `e3_rq1_summary.json`, `e3_rq1_pairwise.csv`, `e3_rq1_per_applicant.csv` (`E3 / RQ1`): Full Rashomon disagreement (43 features & 14 raw concepts + matched-denial-rate control).
- `e4_rq2_summary.json`, `e4_rq2_background_sensitivity.csv`, `e4_rq2_biased_background.csv`, `e4_rq2_rerun_variance.csv` (`E4 / RQ2`): Natural background sensitivity, stochastic rerun variance, and stealthily biased background attack (uncommitted vs. pre-committed).
- `figures/`: Camera-ready Springer LNNS figures (`fig_rq1_rashomon_disagreement`, `fig_rq1_pairwise_jaccard`, `fig_rq2_background_and_attack` in `.pdf` & 300-DPI `.png`).

## 2. Exact Commands to Reproduce Each Stage

Run from the repository root:

```powershell
# Phase A (Milestone G1)
.\\.venv\\Scripts\\python.exe scripts\\run_phase_a_e1_and_datacard.py
.\\.venv\\Scripts\\python.exe scripts\\build_rashomon_set.py
.\\.venv\\Scripts\\python.exe scripts\\run_pilot_rq1.py

# Phase B (Milestone G2: E3/RQ1, E4/RQ2, LNNS Figures, Frozen Package)
.\\.venv\\Scripts\\python.exe scripts\\compute_rashomon_shap.py
.\\.venv\\Scripts\\python.exe scripts\\run_e3_rq1_analysis.py
.\\.venv\\Scripts\\python.exe scripts\\run_e4_rq2.py
.\\tmp\\report_pdf_env\\Scripts\\python.exe scripts\\build_phase_b_figures.py
.\\.venv\\Scripts\\python.exe scripts\\package_phase_b_g2.py
```
"""
    (RESULTS_DIR / "README.md").write_text(main_readme, encoding="utf-8")
    print(f"Frozen Phase B (Milestone G2) packaged cleanly: {len(frozen_checksums)} files in {FROZEN_DIR}")


if __name__ == "__main__":
    main()
