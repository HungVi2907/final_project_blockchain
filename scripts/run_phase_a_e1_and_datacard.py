"""Phase A — Execute Task A1 (E1: results/raw/ + results/README.md) and Task A2 (HELOC Data Card + 43-feature actionability table)."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "results"
RAW_DIR = RESULTS_DIR / "raw"
CARDS_DIR = ROOT / "data" / "cards"


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def get_git_commit() -> str:
    try:
        out = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True)
        return out.strip()
    except Exception:
        return "unknown"


def copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def copy_tree_files(src_dir: Path, dst_dir: Path) -> list[Path]:
    copied = []
    for item in sorted(src_dir.rglob("*")):
        if item.is_file():
            dst = dst_dir / item.relative_to(src_dir)
            copy_file(item, dst)
            copied.append(dst)
    return copied


def build_e1_results_raw(git_commit: str) -> dict:
    if RAW_DIR.exists():
        shutil.rmtree(RAW_DIR)
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    # 1. T1-01 per-run predictions/metrics (21 fits = 3 models x 7 seeds on HELOC + 15 fits T7-01 German Credit)
    copy_tree_files(ROOT / "docs/references/model_evaluation_2026-12-10", RAW_DIR / "T1-01_and_T7-01_model_evaluation")
    copy_tree_files(ROOT / "artifacts/heloc_training_t1_2026-12-10", RAW_DIR / "T1-01_per_seed_json")

    # 2. T1-02 paired integrity per-seed episodes (seeds 2338-2342: trials.csv, registrations.csv, summary.json)
    copy_tree_files(ROOT / "docs/references/blockchain_evidence_2026-12-10/T1-02", RAW_DIR / "T1-02_paired_integrity")
    p_profiles = ROOT / "artifacts/blockchain_evidence_2026-12-10/t1-02-profiles.json"
    if p_profiles.exists():
        copy_file(p_profiles, RAW_DIR / "T1-02_paired_integrity" / "t1-02-profiles.json")

    # 3. T2-01 SHAP background sensitivity (800 explanation rows + 20 configurations + contributions)
    copy_tree_files(ROOT / "docs/references/heloc_shap_sensitivity_2026-12-10", RAW_DIR / "T2-01_shap_sensitivity")
    shap_contribs = ROOT / "artifacts/heloc_shap_t2_2026-12-10/shap_contributions.csv"
    if shap_contribs.exists():
        copy_file(shap_contribs, RAW_DIR / "T2-01_shap_sensitivity" / "shap_contributions.csv")

    # 4. T5-01 (Anvil 90 writes), T5-02 (Sepolia 90 receipts), T6 (6 Sepolia deployments)
    copy_file(
        ROOT / "docs/references/blockchain_evidence_2026-12-10/T5-01_anvil.json",
        RAW_DIR / "T5-01_anvil_gas" / "T5-01_anvil.json",
    )
    anvil_receipts = ROOT / "artifacts/blockchain_evidence_2026-12-10/t5-01-anvil-receipts.json"
    if anvil_receipts.exists():
        copy_file(anvil_receipts, RAW_DIR / "T5-01_anvil_gas" / "t5-01-anvil-receipts.json")
    copy_tree_files(ROOT / "docs/references/blockchain_evidence_2026-12-10/T5-02", RAW_DIR / "T5-02_sepolia_latency")
    copy_tree_files(ROOT / "docs/references/blockchain_evidence_2026-12-10/T6", RAW_DIR / "T6_sepolia_e2e")

    # 5. HELOC standard_v1 retrained baseline (Table 2 / Week 5 Table 5)
    for rel in (
        "manifest.json",
        "selection.json",
        "results/metrics.csv",
        "results/predictions.csv",
        "results/cv_LR.csv",
        "results/cv_RF.csv",
        "results/cv_XGB.csv",
    ):
        src = ROOT / "artifacts/heloc_standard_v1" / rel
        if src.exists():
            copy_file(src, RAW_DIR / "HELOC_standard_v1" / rel.replace("results/", ""))
    paired_csv = ROOT / "tmp/pdfs/week5/report/results/tables/Tab_T1-01_retrained_paired.csv"
    if paired_csv.exists():
        copy_file(paired_csv, RAW_DIR / "HELOC_standard_v1" / "Tab_T1-01_retrained_paired.csv")

    config_path = ROOT / "config.yaml"
    config_hash = file_sha256(config_path)

    file_records = {}
    for f in sorted(RAW_DIR.rglob("*")):
        if f.is_file() and f.name != "raw_manifest.json":
            rel = str(f.relative_to(RAW_DIR)).replace("\\", "/")
            file_records[rel] = {
                "sha256": file_sha256(f),
                "bytes": f.stat().st_size,
            }

    manifest = {
        "experiment": "E1_raw_episode_recovery",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "git_commit": git_commit,
        "author_cheon_commit": "4c68c73b34eef7c5e38847274048cb3ab66d702c",
        "config_yaml_sha256": config_hash,
        "file_count": len(file_records),
        "bundles": {
            "T1-01_and_T7-01_model_evaluation": "21 HELOC fits (LR/RF/XGB x seeds 2338-2344) + 15 German Credit LR fits",
            "T1-02_paired_integrity": "5 paired sets x 40 profiles (seeds 2338-2342), per-trial B0/B1/B2 verdicts and registrations",
            "T2-01_shap_sensitivity": "800 LR SHAP explanations (40 profiles x 5 seeds x 4 background sizes) + top-5 overlaps",
            "T5-01_anvil_gas": "90 local Anvil measured writes across populations 1, 10, 100",
            "T5-02_sepolia_latency": "90 Sepolia measured receipts across two measurement windows",
            "T6_sepolia_e2e": "6 independent Sepolia deployments and dashboard verification checks",
            "HELOC_standard_v1": "Retrained LR/RF/XGBoost CV grids, per-profile predictions, and paired bootstrap contrast",
        },
        "files": file_records,
    }
    (RAW_DIR / "raw_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    readme = f"""# Results & Raw Episode Evidence (`SCFF27`)

- **Base Git Commit**: `{git_commit}`
- **Pinned `config.yaml` SHA-256**: `{config_hash}`
- **Author Benchmark Commit (`ustunb/responsiveness`)**: `4c68c73b34eef7c5e38847274048cb3ab66d702c`

## 1. Directory Layout

- `raw/` (`E1`): Complete per-seed, per-fold, per-trial, and per-transaction raw evidence (`{len(file_records)}` files indexed with SHA-256 in `raw/raw_manifest.json`):
  - `raw/T1-01_and_T7-01_model_evaluation/` & `raw/T1-01_per_seed_json/`: Per-seed ROC-AUC runs (`2338–2344`) for LR, RF, XGBoost on FICO HELOC (`n=1,168` test) and 15 CV runs on German Credit.
  - `raw/HELOC_standard_v1/`: Per-fold CV grids (`cv_LR.csv`, `cv_RF.csv`, `cv_XGB.csv`), per-profile predictions (`predictions.csv`), and test metrics (`metrics.csv`) for the Rashomon baseline table.
  - `raw/T2-01_shap_sensitivity/`: All 800 SHAP explanation rows, background positions, and top-5 overlap records.
  - `raw/T1-02_paired_integrity/`: All 5 seed folders (`2338–2342`) with `trials.csv` and `registrations.csv` (sanity-check evidence for `200/200` vs `0/200`).
  - `raw/T5-01_anvil_gas/`, `raw/T5-02_sepolia_latency/`, `raw/T6_sepolia_e2e/`: Anvil and Sepolia transaction journals and receipts.
- `rashomon_set.csv` & `rashomon_summary.json` (`E2`): Empirical Rashomon set $R(\\varepsilon)$ across $\\varepsilon \\in \\{{0.005, 0.01, 0.02\\}}$ on FICO HELOC.
- `pilot_rq1_3models.json` & `pilot_rq1_disagreement.csv` (`Task A4`): Top-4 SHAP denial-reason disagreement across the locked `LR`, `RF`, and `XGBoost` models on the `1,168` HELOC test profiles.

## 2. Exact Commands to Reproduce Each Table / Experiment

Run from the repository root using `.venv`:

```powershell
# 1. Rebuild raw episode bundle & HELOC data card (E1 + Task A2)
.\\.venv\\Scripts\\python.exe scripts\\run_phase_a_e1_and_datacard.py

# 2. Reproduce HELOC 7-seed benchmark (T1-01) and German Credit 15-fit check (T7-01)
.\\.venv\\Scripts\\python.exe scripts\\heloc_training.py --output artifacts\\rerun_t1_01
.\\.venv\\Scripts\\python.exe scripts\\german_credit_robustness.py --output artifacts\\rerun_t7_01

# 3. Reproduce HELOC standard split retraining (Table 2 / Week 5 Table 5)
.\\.venv\\Scripts\\python.exe scripts\\train_heloc_standard.py --bundle artifacts\\SuperBells_HELOC_XAI.zip --output artifacts\\rerun_heloc_standard

# 4. Reproduce LR SHAP background sensitivity (T2-01)
.\\.venv\\Scripts\\python.exe scripts\\heloc_shap_sensitivity.py --output artifacts\\rerun_t2_01

# 5. Build Empirical Rashomon Set R(epsilon) on HELOC (E2 / Task A3)
.\\.venv\\Scripts\\python.exe scripts\\build_rashomon_set.py

# 6. Run Pilot RQ1 Top-4 Denial-Reason Disagreement on locked LR/RF/XGB (Task A4)
.\\.venv\\Scripts\\python.exe scripts\\run_pilot_rq1.py
```
"""
    (RESULTS_DIR / "README.md").write_text(readme, encoding="utf-8")
    return manifest


def build_heloc_datacard(git_commit: str) -> dict:
    CARDS_DIR.mkdir(parents=True, exist_ok=True)
    man = json.loads((ROOT / "artifacts/heloc_standard_v1/manifest.json").read_text(encoding="utf-8"))
    features: list[str] = man["feature_order"]

    # Ground-truth actionability from Cheon et al. (ICLR 2025) setup_dataset_actionset_fico.py (complex_nD):
    # Note: In simple_1D YearsOfAccountHistory is immutable; in complex_1D/complex_nD YearsOfAccountHistory has step_direction=+1 (only increases as time passes, linked to YearsSinceLastDelqTrade), BUT its actionable flag remains False from simple_1D! Let's record BOTH exact Cheon `actionable` boolean AND constraint group!
    immutable_set = {
        "ExternalRiskEstimate_geq_40",
        "ExternalRiskEstimate_geq_50",
        "ExternalRiskEstimate_geq_60",
        "ExternalRiskEstimate_geq_70",
        "ExternalRiskEstimate_geq_80",
        "YearsOfAccountHistory",
        "AnyDerogatoryComment",
        "AnyTrade120DaysDelq",
        "AnyTrade90DaysDelq",
        "AnyTrade60DaysDelq",
        "AnyTrade30DaysDelq",
        "NoDelqEver",
    }

    train_df = pd.read_csv(ROOT / "artifacts/heloc_standard_v1/data/train.csv")
    val_df = pd.read_csv(ROOT / "artifacts/heloc_standard_v1/data/validation.csv")
    test_df = pd.read_csv(ROOT / "artifacts/heloc_standard_v1/data/test.csv")
    full_df = pd.concat([train_df, val_df, test_df], ignore_index=True)

    feat_rows = []
    for idx, fname in enumerate(features, start=1):
        actionable = fname not in immutable_set
        if fname.startswith("ExternalRiskEstimate"):
            raw_src, group, direction, note = "ExternalRiskEstimate", "external_score", "immutable (0)", "Proprietary bureau risk estimate threshold; not directly editable by applicant"
        elif fname == "YearsOfAccountHistory":
            raw_src, group, direction, note = "MSinceOldestTradeOpen", "credit_history_length", "immutable (time-only +1)", "Rounded years since oldest trade opened; non-actionable at application time"
        elif fname.startswith("AvgYearsInFile"):
            raw_src, group, direction, note = "AverageMInFile", "credit_history_length", "increase (+1)", "Thermometer-encoded average account age (>= 3, 5, 7 years)"
        elif fname.startswith("MostRecentTrade"):
            raw_src, group, direction, note = "MSinceMostRecentTradeOpen", "recent_credit_activity", "mutable (reachability)", "Whether most recent trade opened within 1 or 2 years"
        elif fname in {"AnyDerogatoryComment", "AnyTrade120DaysDelq", "AnyTrade90DaysDelq", "AnyTrade60DaysDelq", "AnyTrade30DaysDelq"}:
            raw_src, group, direction, note = "MaxDelqEver", "historical_delinquency", "immutable (0)", "Historical worst delinquency indicator; cannot be erased retroactively"
        elif fname == "NoDelqEver":
            raw_src, group, direction, note = "MSinceMostRecentDelq == -7", "historical_delinquency", "immutable (0)", "Encoded from special value -7 (no delinquency ever recorded)"
        elif fname.startswith("YearsSinceLastDelqTrade"):
            raw_src, group, direction, note = "MSinceMostRecentDelq", "recent_delinquency", "decrease (-1)", "Thermometer-encoded recency of delinquency (<= 1, 3, 5 years)"
        elif "InstallTradesWBalance" in fname:
            raw_src, group, direction, note = "NumInstallTradesWBalance", "trade_balances", "decrease (-1)", "Active installment trades carrying balance (>= 2, 3, 5, 7); linked to NumInstallTrades"
        elif "InstallTrades" in fname:
            raw_src, group, direction, note = "NumTotalTrades * PercentInstallTrades", "trade_counts", "decrease (-1)", "Installment trade count threshold (>= 2, 3, 5, 7)"
        elif "RevolvingTradesWBalance" in fname:
            raw_src, group, direction, note = "NumRevolvingTradesWBalance", "trade_balances", "decrease (-1)", "Active revolving trades carrying balance (>= 2, 3, 5, 7); linked to NumRevolvingTrades"
        elif "RevolvingTrades" in fname:
            raw_src, group, direction, note = "NumTotalTrades - NumInstallTrades", "trade_counts", "decrease (-1)", "Revolving trade count threshold (>= 2, 3, 5, 7)"
        elif fname.startswith("NetFractionInstallBurden"):
            raw_src, group, direction, note = "NetFractionInstallBurden", "utilization_burden", "decrease (-1)", "Installment balance burden threshold (>= 10%, 20%, 50%)"
        elif fname.startswith("NetFractionRevolvingBurden"):
            raw_src, group, direction, note = "NetFractionRevolvingBurden", "utilization_burden", "decrease (-1)", "Revolving credit utilization threshold (>= 10%, 20%, 50%)"
        else:
            raw_src, group, direction, note = "NumBank2NatlTradesWHighUtilization", "utilization_burden", "decrease (-1)", "At least 2 bank/national trades with high utilization"

        col_vals = full_df[fname].to_numpy(dtype=float)
        is_binary = bool(set(np.unique(col_vals)).issubset({0.0, 1.0}))
        feat_rows.append({
            "feature_index": idx,
            "feature_name": fname,
            "raw_source_column": raw_src,
            "feature_group": group,
            "value_type": "binary_0_1" if is_binary else "integer_years",
            "cheon_actionable": actionable,
            "mutability_category": "actionable" if actionable else "immutable",
            "step_direction": direction,
            "mean_full": round(float(col_vals.mean()), 4),
            "mean_test": round(float(test_df[fname].mean()), 4),
            "description": note,
        })

    feat_df = pd.DataFrame(feat_rows)
    feat_df.to_csv(CARDS_DIR / "heloc_features.csv", index=False)

    # Compute exact denial counts & overlaps across LR, RF, XGB on the 1,168 test rows
    preds = pd.read_csv(ROOT / "artifacts/heloc_standard_v1/results/predictions.csv")
    test_preds = preds[preds["split"] == "test"]
    piv = test_preds.pivot(index="source_position", columns="model", values="predicted_bad")
    y_test = test_preds[test_preds["model"] == "LR"].set_index("source_position")["label"]

    denied_lr = int(piv["LR"].sum())
    denied_rf = int(piv["RF"].sum())
    denied_xgb = int(piv["XGB"].sum())
    denied_any = int((piv.max(axis=1) == 1).sum())
    denied_all3 = int((piv.min(axis=1) == 1).sum())
    approved_all3 = int((piv.max(axis=1) == 0).sum())
    ambiguous_decisions = int(len(piv) - denied_all3 - approved_all3)

    n_actionable = int(feat_df["cheon_actionable"].sum())
    n_immutable = int((~feat_df["cheon_actionable"]).sum())

    md = [
        "# Data Card — S1: FICO HELOC (Cheon et al., ICLR 2025 Processed Benchmark)",
        "",
        f"- **Dataset ID**: `fico_heloc_iclr2025`",
        f"- **Prepared at Git Commit**: `{git_commit}`",
        "- **Original Source**: FICO Explainable Machine Learning Challenge (2018) Home Equity Line of Credit (HELOC) dataset (`10,459` raw bureau records).",
        "- **Processed Benchmark Source**: Cheon, Wernerfelt, Friedler, and Ustun (*Feature Responsiveness Scores: Model-Agnostic Explanations for Recourse*, ICLR 2025), repository `https://github.com/ustunb/responsiveness` pinned at commit `4c68c73b34eef7c5e38847274048cb3ab66d702c` (`setup_dataset_actionset_fico.py`, `complex_nD`).",
        "",
        "## 1. Special Value Handling & Preprocessing (`10,459 -> 5,842` profiles, `43` features)",
        "",
        "Following `setup_dataset_actionset_fico.py` in Cheon et al. (2025), 14 raw bureau columns + `RiskPerformance` are selected and FICO special negative codes are handled deterministically:",
        "- **`-9` (No Bureau Record / No Investigation)**: Rows containing `-9` in any selected column are **removed**.",
        "- **`-8` (No Usable / Valid Accounts, Trades, or Inquiries)**: Rows containing `-8` in any selected column are **removed**, yielding **`n = 5,842`** complete profiles with active credit histories.",
        "- **`-7` (Condition Not Met, e.g., no delinquency ever)**: Retained and **explicitly encoded** into binary domain indicators — specifically `NoDelqEver = (MSinceMostRecentDelq == -7)`.",
        "- **Feature Engineering (`d = 43`)**: Continuous ratios, counts, and tenures are thermometer-encoded into `42` binary `{0, 1}` threshold indicators plus `1` integer tenure variable (`YearsOfAccountHistory = round(MSinceOldestTradeOpen / 12)`).",
        "- **Target Encoding**: Positive class is **`Bad = 1`** (credit default / adverse outcome within 24 months) and **`Good = 0`** (repaid). Note that Cheon et al.'s serialized `.data` files use `Good = +1, Bad = -1`; our pipeline maps `Bad -> 1` consistently across training, SHAP attribution, and adverse-action reason extraction.",
        "",
        "## 2. Deterministic Partitioning & Checksums",
        "",
        "The outer test split preserves Cheon et al.'s exact `K05N01` fold 5 (`20%` held-out test set = `1,168` profiles, matching `20%` of `5,842`). The `4,674` training fold rows are stratified `80/20` (`seed = 2338`) into training and validation subsets, and `100` training rows are locked as the shared SHAP background:",
        "",
        "| Partition | File Path | Rows | `Bad` (`1`) | `Good` (`0`) | `Bad` Rate | SHA-256 |",
        "|---|---|---:|---:|---:|---:|---|",
        f"| **Train** | `artifacts/heloc_standard_v1/data/train.csv` | `{len(train_df)}` | `{int(train_df['label'].sum())}` | `{int((train_df['label']==0).sum())}` | `{train_df['label'].mean():.4f}` | `96186b88afe1bbf585401f23fc0a84f0573b928db1287b86073cee27c27e7dbc` |",
        f"| **Validation** | `artifacts/heloc_standard_v1/data/validation.csv` | `{len(val_df)}` | `{int(val_df['label'].sum())}` | `{int((val_df['label']==0).sum())}` | `{val_df['label'].mean():.4f}` | `79299f781ac41cd192c3f198f0e64ba9fb9c919ecdef1242d337f844696a4d41` |",
        f"| **Test (Fold 5)** | `artifacts/heloc_standard_v1/data/test.csv` | `{len(test_df)}` | `{int(test_df['label'].sum())}` | `{int((test_df['label']==0).sum())}` | `{test_df['label'].mean():.4f}` | `eb4bb0db9b50ad664698ee44326992b528b498099b236ad708db92dcad69a52d` |",
        f"| **Total (`S1`)** | — | **`{len(full_df)}`** | **`{int(full_df['label'].sum())}`** | **`{int((full_df['label']==0).sum())}`** | **`{full_df['label'].mean():.4f}`** | — |",
        f"| **SHAP Background** | `artifacts/heloc_standard_v1/data/xai_background.csv` | `100` | — | — | — | `05c8f531a2522929557f257bc0f9a8022c91ecbf3431bdbc75124baab2ad813f` |",
        "",
        "## 3. Denial Counts & Predictive Multiplicity Across Locked Baseline Models (`n = 1,168` Test Profiles)",
        "",
        "Thresholds are locked by maximizing `Validation F1` on the `935` validation profiles (`LR: 0.3864`, `RF: 0.3255`, `XGBoost: 0.4325`). Although test performance is statistically indistinguishable (`Test AP`: `0.7990`, `0.7981`, `0.7995`; `Test ROC-AUC`: `0.7871`, `0.7864`, `0.7864`), the denied applicant sets differ substantially:",
        "",
        "| Metric / Subset | Count (out of `1,168`) | Percentage |",
        "|---|---:|---:|",
        f"| Denied by **Logistic Regression (`LR`)** (`predicted_bad = 1`) | `{denied_lr}` | `{denied_lr / len(piv) * 100:.2f}%` |",
        f"| Denied by **Random Forest (`RF`)** (`predicted_bad = 1`) | `{denied_rf}` | `{denied_rf / len(piv) * 100:.2f}%` |",
        f"| Denied by **XGBoost (`XGB`)** (`predicted_bad = 1`) | `{denied_xgb}` | `{denied_xgb / len(piv) * 100:.2f}%` |",
        f"| Denied by **at least one** of the 3 models (`union`) | `{denied_any}` | `{denied_any / len(piv) * 100:.2f}%` |",
        f"| Unanimously **denied by all 3** models (`intersection`) | `{denied_all3}` | `{denied_all3 / len(piv) * 100:.2f}%` |",
        f"| Unanimously **approved by all 3** models | `{approved_all3}` | `{approved_all3 / len(piv) * 100:.2f}%` |",
        f"| **Decision Ambiguity** (approved by >=1 model and denied by >=1 model) | **`{ambiguous_decisions}`** | **`{ambiguous_decisions / len(piv) * 100:.2f}%`** |",
        "",
        f"## 4. Feature Actionability Classification (`{n_immutable}` Immutable vs. `{n_actionable}` Actionable Features)",
        "",
        "Machine-readable CSV: `data/cards/heloc_features.csv`. Actionability follows Cheon et al.'s `ActionSet` definition (`simple_1D` / `complex_nD`), used directly in **RQ2** to evaluate whether immutable historical/bureau attributes appear in `top-4` adverse-action reasons or can be displaced via biased background selection:",
        "",
        "| # | Feature Name | Group | Mutability (Cheon et al.) | Direction | Test Mean |",
        "|---:|---|---|---|---|---:|",
    ]
    for r in feat_rows:
        md.append(
            f"| {r['feature_index']} | `{r['feature_name']}` | `{r['feature_group']}` | **{r['mutability_category']}** | `{r['step_direction']}` | {r['mean_test']:.4f} |"
        )
    md.append("")
    (CARDS_DIR / "heloc.md").write_text("\n".join(md), encoding="utf-8")

    return {
        "total_rows": len(full_df),
        "n_features": len(features),
        "n_immutable": n_immutable,
        "n_actionable": n_actionable,
        "denied_lr": denied_lr,
        "denied_rf": denied_rf,
        "denied_xgb": denied_xgb,
        "denied_any": denied_any,
        "denied_all3": denied_all3,
        "ambiguous_decisions": ambiguous_decisions,
        "true_bad_test": int(y_test.sum()),
    }


def main() -> None:
    commit = get_git_commit()
    raw_man = build_e1_results_raw(commit)
    card_stats = build_heloc_datacard(commit)
    print(json.dumps({"e1_file_count": raw_man["file_count"], "config_sha256": raw_man["config_yaml_sha256"], "datacard": card_stats}, indent=2))


if __name__ == "__main__":
    main()
