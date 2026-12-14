# Data Card — S1: FICO HELOC (Cheon et al., ICLR 2025 Processed Benchmark)

- **Dataset ID**: `fico_heloc_iclr2025`
- **Prepared at Git Commit**: `5e649672d197f834a4826d057103ccd662df8e6f`
- **Original Source**: FICO Explainable Machine Learning Challenge (2018) Home Equity Line of Credit (HELOC) dataset (`10,459` raw bureau records).
- **Processed Benchmark Source**: Cheon, Wernerfelt, Friedler, and Ustun (*Feature Responsiveness Scores: Model-Agnostic Explanations for Recourse*, ICLR 2025), repository `https://github.com/ustunb/responsiveness` pinned at commit `4c68c73b34eef7c5e38847274048cb3ab66d702c` (`setup_dataset_actionset_fico.py`, `complex_nD`).

## 1. Special Value Handling & Preprocessing (`10,459 -> 5,842` profiles, `43` features)

Following `setup_dataset_actionset_fico.py` in Cheon et al. (2025), 14 raw bureau columns + `RiskPerformance` are selected and FICO special negative codes are handled deterministically:
- **`-9` (No Bureau Record / No Investigation)**: Rows containing `-9` in any selected column are **removed**.
- **`-8` (No Usable / Valid Accounts, Trades, or Inquiries)**: Rows containing `-8` in any selected column are **removed**, yielding **`n = 5,842`** complete profiles with active credit histories.
- **`-7` (Condition Not Met, e.g., no delinquency ever)**: Retained and **explicitly encoded** into binary domain indicators — specifically `NoDelqEver = (MSinceMostRecentDelq == -7)`.
- **Feature Engineering (`d = 43`)**: Continuous ratios, counts, and tenures are thermometer-encoded into `42` binary `{0, 1}` threshold indicators plus `1` integer tenure variable (`YearsOfAccountHistory = round(MSinceOldestTradeOpen / 12)`).
- **Target Encoding**: Positive class is **`Bad = 1`** (credit default / adverse outcome within 24 months) and **`Good = 0`** (repaid). Note that Cheon et al.'s serialized `.data` files use `Good = +1, Bad = -1`; our pipeline maps `Bad -> 1` consistently across training, SHAP attribution, and adverse-action reason extraction.

## 2. Deterministic Partitioning & Checksums

The outer test split preserves Cheon et al.'s exact `K05N01` fold 5 (`20%` held-out test set = `1,168` profiles, matching `20%` of `5,842`). The `4,674` training fold rows are stratified `80/20` (`seed = 2338`) into training and validation subsets, and `100` training rows are locked as the shared SHAP background:

| Partition | File Path | Rows | `Bad` (`1`) | `Good` (`0`) | `Bad` Rate | SHA-256 |
|---|---|---:|---:|---:|---:|---|
| **Train** | `artifacts/heloc_standard_v1/data/train.csv` | `3739` | `1994` | `1745` | `0.5333` | `96186b88afe1bbf585401f23fc0a84f0573b928db1287b86073cee27c27e7dbc` |
| **Validation** | `artifacts/heloc_standard_v1/data/validation.csv` | `935` | `499` | `436` | `0.5337` | `79299f781ac41cd192c3f198f0e64ba9fb9c919ecdef1242d337f844696a4d41` |
| **Test (Fold 5)** | `artifacts/heloc_standard_v1/data/test.csv` | `1168` | `623` | `545` | `0.5334` | `eb4bb0db9b50ad664698ee44326992b528b498099b236ad708db92dcad69a52d` |
| **Total (`S1`)** | — | **`5842`** | **`3116`** | **`2726`** | **`0.5334`** | — |
| **SHAP Background** | `artifacts/heloc_standard_v1/data/xai_background.csv` | `100` | — | — | — | `05c8f531a2522929557f257bc0f9a8022c91ecbf3431bdbc75124baab2ad813f` |

## 3. Denial Counts & Predictive Multiplicity Across Locked Baseline Models (`n = 1,168` Test Profiles)

Thresholds are locked by maximizing `Validation F1` on the `935` validation profiles (`LR: 0.3864`, `RF: 0.3255`, `XGBoost: 0.4325`). Although test performance is statistically indistinguishable (`Test AP`: `0.7990`, `0.7981`, `0.7995`; `Test ROC-AUC`: `0.7871`, `0.7864`, `0.7864`), the denied applicant sets differ substantially:

| Metric / Subset | Count (out of `1,168`) | Percentage |
|---|---:|---:|
| Denied by **Logistic Regression (`LR`)** (`predicted_bad = 1`) | `820` | `70.21%` |
| Denied by **Random Forest (`RF`)** (`predicted_bad = 1`) | `933` | `79.88%` |
| Denied by **XGBoost (`XGB`)** (`predicted_bad = 1`) | `750` | `64.21%` |
| Denied by **at least one** of the 3 models (`union`) | `933` | `79.88%` |
| Unanimously **denied by all 3** models (`intersection`) | `733` | `62.76%` |
| Unanimously **approved by all 3** models | `235` | `20.12%` |
| **Decision Ambiguity** (approved by >=1 model and denied by >=1 model) | **`200`** | **`17.12%`** |

## 4. Feature Actionability Classification (`12` Immutable vs. `31` Actionable Features)

Machine-readable CSV: `data/cards/heloc_features.csv`. Actionability follows Cheon et al.'s `ActionSet` definition (`simple_1D` / `complex_nD`), used directly in **RQ2** to evaluate whether immutable historical/bureau attributes appear in `top-4` adverse-action reasons or can be displaced via biased background selection:

| # | Feature Name | Group | Mutability (Cheon et al.) | Direction | Test Mean |
|---:|---|---|---|---|---:|
| 1 | `ExternalRiskEstimate_geq_40` | `external_score` | **immutable** | `immutable (0)` | 0.9991 |
| 2 | `ExternalRiskEstimate_geq_50` | `external_score` | **immutable** | `immutable (0)` | 0.9914 |
| 3 | `ExternalRiskEstimate_geq_60` | `external_score` | **immutable** | `immutable (0)` | 0.8664 |
| 4 | `ExternalRiskEstimate_geq_70` | `external_score` | **immutable** | `immutable (0)` | 0.5300 |
| 5 | `ExternalRiskEstimate_geq_80` | `external_score` | **immutable** | `immutable (0)` | 0.2106 |
| 6 | `YearsOfAccountHistory` | `credit_history_length` | **immutable** | `immutable (time-only +1)` | 16.6096 |
| 7 | `AvgYearsInFile_geq_3` | `credit_history_length` | **actionable** | `increase (+1)` | 0.9469 |
| 8 | `AvgYearsInFile_geq_5` | `credit_history_length` | **actionable** | `increase (+1)` | 0.7551 |
| 9 | `AvgYearsInFile_geq_7` | `credit_history_length` | **actionable** | `increase (+1)` | 0.4358 |
| 10 | `MostRecentTradeWithinLastYear` | `recent_credit_activity` | **actionable** | `mutable (reachability)` | 0.9170 |
| 11 | `MostRecentTradeWithinLast2Years` | `recent_credit_activity` | **actionable** | `mutable (reachability)` | 0.9846 |
| 12 | `AnyDerogatoryComment` | `historical_delinquency` | **immutable** | `immutable (0)` | 0.0736 |
| 13 | `AnyTrade120DaysDelq` | `historical_delinquency` | **immutable** | `immutable (0)` | 0.0283 |
| 14 | `AnyTrade90DaysDelq` | `historical_delinquency` | **immutable** | `immutable (0)` | 0.0308 |
| 15 | `AnyTrade60DaysDelq` | `historical_delinquency` | **immutable** | `immutable (0)` | 0.1104 |
| 16 | `AnyTrade30DaysDelq` | `historical_delinquency` | **immutable** | `immutable (0)` | 0.3125 |
| 17 | `NoDelqEver` | `historical_delinquency` | **immutable** | `immutable (0)` | 0.4443 |
| 18 | `YearsSinceLastDelqTrade_leq_1` | `recent_delinquency` | **actionable** | `decrease (-1)` | 0.4443 |
| 19 | `YearsSinceLastDelqTrade_leq_3` | `recent_delinquency` | **actionable** | `decrease (-1)` | 0.4443 |
| 20 | `YearsSinceLastDelqTrade_leq_5` | `recent_delinquency` | **actionable** | `decrease (-1)` | 0.4443 |
| 21 | `NumInstallTrades_geq_2` | `trade_counts` | **actionable** | `decrease (-1)` | 0.9563 |
| 22 | `NumInstallTradesWBalance_geq_2` | `trade_balances` | **actionable** | `decrease (-1)` | 0.9015 |
| 23 | `NumRevolvingTrades_geq_2` | `trade_counts` | **actionable** | `decrease (-1)` | 0.9889 |
| 24 | `NumRevolvingTradesWBalance_geq_2` | `trade_balances` | **actionable** | `decrease (-1)` | 0.8921 |
| 25 | `NumInstallTrades_geq_3` | `trade_counts` | **actionable** | `decrease (-1)` | 0.9118 |
| 26 | `NumInstallTradesWBalance_geq_3` | `trade_balances` | **actionable** | `decrease (-1)` | 0.5171 |
| 27 | `NumRevolvingTrades_geq_3` | `trade_counts` | **actionable** | `decrease (-1)` | 0.9726 |
| 28 | `NumRevolvingTradesWBalance_geq_3` | `trade_balances` | **actionable** | `decrease (-1)` | 0.7337 |
| 29 | `NumInstallTrades_geq_5` | `trade_counts` | **actionable** | `decrease (-1)` | 0.7551 |
| 30 | `NumInstallTradesWBalance_geq_5` | `trade_balances` | **actionable** | `decrease (-1)` | 0.1216 |
| 31 | `NumRevolvingTrades_geq_5` | `trade_counts` | **actionable** | `decrease (-1)` | 0.9178 |
| 32 | `NumRevolvingTradesWBalance_geq_5` | `trade_balances` | **actionable** | `decrease (-1)` | 0.4110 |
| 33 | `NumInstallTrades_geq_7` | `trade_counts` | **actionable** | `decrease (-1)` | 0.5908 |
| 34 | `NumInstallTradesWBalance_geq_7` | `trade_balances` | **actionable** | `decrease (-1)` | 0.0377 |
| 35 | `NumRevolvingTrades_geq_7` | `trade_counts` | **actionable** | `decrease (-1)` | 0.8664 |
| 36 | `NumRevolvingTradesWBalance_geq_7` | `trade_balances` | **actionable** | `decrease (-1)` | 0.2080 |
| 37 | `NetFractionInstallBurden_geq_10` | `utilization_burden` | **actionable** | `decrease (-1)` | 0.9760 |
| 38 | `NetFractionInstallBurden_geq_20` | `utilization_burden` | **actionable** | `decrease (-1)` | 0.9478 |
| 39 | `NetFractionInstallBurden_geq_50` | `utilization_burden` | **actionable** | `decrease (-1)` | 0.7748 |
| 40 | `NetFractionRevolvingBurden_geq_10` | `utilization_burden` | **actionable** | `decrease (-1)` | 0.7937 |
| 41 | `NetFractionRevolvingBurden_geq_20` | `utilization_burden` | **actionable** | `decrease (-1)` | 0.6592 |
| 42 | `NetFractionRevolvingBurden_geq_50` | `utilization_burden` | **actionable** | `decrease (-1)` | 0.3459 |
| 43 | `NumBank2NatlTradesWHighUtilizationGeq2` | `utilization_burden` | **actionable** | `decrease (-1)` | 0.2988 |
