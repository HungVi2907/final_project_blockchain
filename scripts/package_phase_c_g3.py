"""Freeze and package Milestone G3 (Phase C: E5/RQ3, E6/Gas Cancun vs Amsterdam,
E7/German Credit Generalization, and LNNS Figures) into `results/phase_c_g3_frozen/`
with SHA-256 manifest and updated `results/README.md`.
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
FROZEN_DIR = RESULTS_DIR / "phase_c_g3_frozen"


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

    if FROZEN_DIR.exists():
        shutil.rmtree(FROZEN_DIR)
    FROZEN_DIR.mkdir(parents=True, exist_ok=True)

    table_files = [
        "e5_rq3_threat_reduction.csv",
        "e5_rq3_bg_audit.csv",
        "e6_gas_cancun_vs_amsterdam.csv",
        "e7_german_rq1_pairwise.csv",
    ]
    summary_files = [
        "e5_rq3_summary.json",
        "e6_gas_summary.json",
        "e7_german_rq1_summary.json",
    ]
    figure_files = [
        "fig_rq3_gas_merkle_hardforks.pdf",
        "fig_rq3_gas_merkle_hardforks.png",
        "fig_rq3_threat_and_audit.pdf",
        "fig_rq3_threat_and_audit.png",
        "fig_e7_german_generalization.pdf",
        "fig_e7_german_generalization.png",
    ]
    contract_and_code = [
        "contracts/PreCommittedDecisionRegistry.vy",
        "src/credit_audit/precommit.py",
        "tests/test_precommit.py",
        "scripts/run_e5_rq3_threat_audit.py",
        "scripts/run_e6_gas_hardforks.py",
        "scripts/run_e7_german_rq1.py",
        "scripts/build_phase_c_figures.py",
    ]

    for name in table_files:
        copy_file(RESULTS_DIR / name, FROZEN_DIR / "tables" / name)
    for name in summary_files:
        copy_file(RESULTS_DIR / name, FROZEN_DIR / "summaries" / name)
    for name in figure_files:
        copy_file(RESULTS_DIR / "figures" / name, FROZEN_DIR / "figures" / name)

    e5 = json.loads((RESULTS_DIR / "e5_rq3_summary.json").read_text(encoding="utf-8"))
    e6 = json.loads((RESULTS_DIR / "e6_gas_summary.json").read_text(encoding="utf-8"))
    e7 = json.loads((RESULTS_DIR / "e7_german_rq1_summary.json").read_text(encoding="utf-8"))

    rec = e6["legacy_register_record_reconciliation"]
    g3_readme = [
        "# Milestone G3 — Phase C Frozen Results Package (`RQ3`, Gas Hardforks & `E7`)",
        "",
        "- **Status**: `PHASE_C_G3_FROZEN`",
        f"- **Frozen UTC**: `{datetime.now(timezone.utc).isoformat()}`",
        f"- **Git Commit**: `{commit}`",
        f"- **Pinned `config.yaml` SHA-256**: `{config_sha}`",
        "",
        "## 1. Headline Findings — `RQ3` (`E5`: Threat Reduction & Background Audit)",
        "",
        "- **Post-hoc Model Switching (`RQ1`)**: 100% blocked once `h_cfg` is anchored (`96.0%–99.2%` top-4 freedom reduced to `0%`).",
        "- **Post-hoc Background Shopping (`RQ2`)**: Per-applicant biased sampling blocked; global pre-committed background reduces displacement by up to `-17.5 pp` (`NoDelqEver` at `delta=0.10`: `28.2% -> 10.8%`).",
        "- **Off-Chain Background Distribution Audit**: `100%` of globally biased backgrounds are flagged at every tested budget `delta >= 0.05` (`ESS ratio <= 0.556`, `max z >= 0.254`).",
        "",
        "## 2. Headline Findings — `E6`: EIP-8037 Gas Reconciliation & Merkle Batching",
        "",
        f"- **Exact EIP-8037 Reconciliation (`DecisionRegistry.register_record`)**: Anvil Cancun `{rec['anvil_cancun_median_gas']:,}` gas -> Anvil Amsterdam `{rec['anvil_amsterdam_median_gas']:,}` gas, matching Sepolia (`{rec['sepolia_t5_02_median_gas']:,}` gas) to the exact unit (`diff = {rec['sepolia_vs_amsterdam_diff_gas']}`).",
        "- **Merkle Batching (`PreCommittedDecisionRegistry.register_batch`) under Amsterdam**:",
        "  - `N=1`: `464,125` gas/decision | `N=16`: `29,007.81` | `N=128`: `3,625.98` | `N=1024`: **`453.25` gas/decision** (~`780x` cheaper than single `register_record`).",
        "",
        "## 3. Headline Findings — `E7`: Generalization Check on `german_uci144`",
        "",
    ]
    for eps_str, blk in e7["results_by_epsilon"].items():
        r20 = blk["raw_20_attributes_k4_denied_any"]
        g3_readme.append(
            f"- `eps={eps_str}` ({blk['n_models']} models `{blk['by_family']}`): ambiguity `{blk['predictive_multiplicity']['decision_ambiguity_rate']*100:.1f}%`, "
            f"20-attr top-4 diff `{r20['any_top4_set_disagreement_rate']*100:.1f}%`, #1 diff `{r20['any_top1_disagreement_rate']*100:.1f}%`, "
            f"Jaccard within `{r20['mean_pairwise_jaccard_within_family']}` vs cross `{r20['mean_pairwise_jaccard_cross_family']}`."
        )
    g3_readme.append("")
    (FROZEN_DIR / "README.md").write_text("\n".join(g3_readme), encoding="utf-8")

    frozen_checksums = {}
    for p in sorted(FROZEN_DIR.rglob("*")):
        if p.is_file() and p.name != "PHASE_C_G3_MANIFEST.json":
            rel = str(p.relative_to(FROZEN_DIR)).replace("\\", "/")
            frozen_checksums[rel] = {"sha256": file_sha256(p), "bytes": p.stat().st_size}

    code_checksums = {
        s: {"sha256": file_sha256(ROOT / s), "bytes": (ROOT / s).stat().st_size}
        for s in contract_and_code
    }

    manifest = {
        "status": "PHASE_C_G3_FROZEN",
        "milestone": "G3 (RQ3 + E6 + E7)",
        "frozen_date": "2026-12-14",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "git_commit": commit,
        "config_yaml_sha256": config_sha,
        "e6_sepolia_amsterdam_diff_gas": rec["sepolia_vs_amsterdam_diff_gas"],
        "e7_all_shap_additivity_passed": e7["all_passed_additivity_1e4"],
        "frozen_file_count": len(frozen_checksums),
        "frozen_files": frozen_checksums,
        "contracts_and_scripts": code_checksums,
    }
    manifest_text = json.dumps(manifest, indent=2) + "\n"
    (FROZEN_DIR / "PHASE_C_G3_MANIFEST.json").write_text(manifest_text, encoding="utf-8")
    (RESULTS_DIR / "PHASE_C_G3_MANIFEST.json").write_text(manifest_text, encoding="utf-8")

    # Update results/README.md to cover Phases A, B, and C
    raw_manifest = json.loads((RESULTS_DIR / "raw/raw_manifest.json").read_text(encoding="utf-8"))
    b_manifest = json.loads((RESULTS_DIR / "PHASE_B_G2_MANIFEST.json").read_text(encoding="utf-8"))
    main_readme = f"""# Results & Reproducible Evidence (`SCFF27`)

- **Latest Git Commit**: `{commit}`
- **Pinned `config.yaml` SHA-256**: `{config_sha}`
- **Author Benchmark Commit (`ustunb/responsiveness`)**: `4c68c73b34eef7c5e38847274048cb3ab66d702c`

## 1. Directory Layout

### Phase A — Milestone G1 (`E1`, `E2`, Pilot `RQ1`)
- `raw/` (`E1`): `{raw_manifest['file_count']}` per-run / per-episode raw evidence files (`T1-01`, `T1-02`, `T2-01`, `T5-01`, `T5-02`, `T6`, `HELOC_standard_v1`).
- `rashomon_set.csv`, `rashomon_set_dedup.csv`, `rashomon_summary.json` (`E2`): Empirical Rashomon set $R(\\varepsilon)$ across $\\varepsilon \\in \\{{0.005, 0.01, 0.02\\}}$ (`30 / 72 / 106` deduplicated models).
- `pilot_rq1_3models.json`, `pilot_rq1_disagreement.csv`: Pilot `RQ1` top-4 disagreement on the 3 locked baseline models.

### Phase B — Milestone G2 (`E3 / RQ1`, `E4 / RQ2`, LNNS Figures) — FROZEN
- `phase_b_g2_frozen/` & `PHASE_B_G2_MANIFEST.json`: Self-contained frozen G2 package (`{b_manifest['frozen_file_count']}` SHA-256 verified files).
- `e3_shap_audit.json`, `e3_rq1_summary.json`, `e3_rq1_pairwise.csv`, `e3_rq1_per_applicant.csv`.
- `e4_rq2_summary.json`, `e4_rq2_background_sensitivity.csv`, `e4_rq2_biased_background.csv`, `e4_rq2_rerun_variance.csv`.

### Phase C — Milestone G3 (`E5 / RQ3`, `E6 / Gas Hardforks`, `E7 / German Credit`) — FROZEN
- `phase_c_g3_frozen/` & `PHASE_C_G3_MANIFEST.json`: Self-contained frozen G3 package (`{len(frozen_checksums)}` SHA-256 verified files).
- `e5_rq3_summary.json`, `e5_rq3_threat_reduction.csv`, `e5_rq3_bg_audit.csv`: Pre-commitment threat reduction & off-chain background audit detectability.
- `e6_gas_summary.json`, `e6_gas_cancun_vs_amsterdam.csv`: Anvil gas study under Cancun vs. Amsterdam (EIP-8037) & Merkle batch sizes `{{1, 16, 128, 1024}}`.
- `e7_german_rq1_summary.json`, `e7_german_rq1_pairwise.csv`: Secondary dataset generalization (`german_uci144`, 20 raw attributes).
- `figures/`: Camera-ready Springer LNNS figures for Phases B & C (`.pdf` & 300-DPI `.png`).

## 2. Exact Commands to Reproduce Each Stage

```powershell
# Phase A (Milestone G1)
.\\.venv\\Scripts\\python.exe scripts\\run_phase_a_e1_and_datacard.py
.\\.venv\\Scripts\\python.exe scripts\\build_rashomon_set.py
.\\.venv\\Scripts\\python.exe scripts\\run_pilot_rq1.py

# Phase B (Milestone G2)
.\\.venv\\Scripts\\python.exe scripts\\compute_rashomon_shap.py
.\\.venv\\Scripts\\python.exe scripts\\run_e3_rq1_analysis.py
.\\.venv\\Scripts\\python.exe scripts\\run_e4_rq2.py
.\\tmp\\report_pdf_env\\Scripts\\python.exe scripts\\build_phase_b_figures.py
.\\.venv\\Scripts\\python.exe scripts\\package_phase_b_g2.py

# Phase C (Milestone G3)
.\\.venv\\Scripts\\python.exe -m pytest -q
.\\.venv\\Scripts\\python.exe scripts\\run_e5_rq3_threat_audit.py
.\\.venv\\Scripts\\python.exe scripts\\run_e6_gas_hardforks.py
.\\.venv\\Scripts\\python.exe scripts\\run_e7_german_rq1.py
.\\tmp\\report_pdf_env\\Scripts\\python.exe scripts\\build_phase_c_figures.py
.\\.venv\\Scripts\\python.exe scripts\\package_phase_c_g3.py
```
"""
    (RESULTS_DIR / "README.md").write_text(main_readme, encoding="utf-8")
    print(f"Frozen Phase C (Milestone G3) packaged cleanly: {len(frozen_checksums)} files in {FROZEN_DIR}")


if __name__ == "__main__":
    main()
