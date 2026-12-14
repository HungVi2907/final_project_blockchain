# Milestone G3 — Phase C Frozen Results Package (`RQ3`, Gas Hardforks & `E7`)

- **Status**: `PHASE_C_G3_FROZEN`
- **Frozen UTC**: `2026-12-14T05:09:35.110261+00:00`
- **Git Commit**: `0ec71cc1dcff90d60971920db385ee90518232d9`
- **Pinned `config.yaml` SHA-256**: `858dd4800992ea99800e3d75b36b371684cb21d0e05cea8ccd25076853ec179f`

## 1. Headline Findings — `RQ3` (`E5`: Threat Reduction & Background Audit)

- **Post-hoc Model Switching (`RQ1`)**: 100% blocked once `h_cfg` is anchored (`96.0%–99.2%` top-4 freedom reduced to `0%`).
- **Post-hoc Background Shopping (`RQ2`)**: Per-applicant biased sampling blocked; global pre-committed background reduces displacement by up to `-17.5 pp` (`NoDelqEver` at `delta=0.10`: `28.2% -> 10.8%`).
- **Off-Chain Background Distribution Audit**: `100%` of globally biased backgrounds are flagged at every tested budget `delta >= 0.05` (`ESS ratio <= 0.556`, `max z >= 0.254`).

## 2. Headline Findings — `E6`: EIP-8037 Gas Reconciliation & Merkle Batching

- **Exact EIP-8037 Reconciliation (`DecisionRegistry.register_record`)**: Anvil Cancun `93,507` gas -> Anvil Amsterdam `351,367` gas, matching Sepolia (`351,367` gas) to the exact unit (`diff = 0`).
- **Merkle Batching (`PreCommittedDecisionRegistry.register_batch`) under Amsterdam**:
  - `N=1`: `464,125` gas/decision | `N=16`: `29,007.81` | `N=128`: `3,625.98` | `N=1024`: **`453.25` gas/decision** (~`780x` cheaper than single `register_record`).

## 3. Headline Findings — `E7`: Generalization Check on `german_uci144`

- `eps=0.01` (6 models `{'LR': 0, 'RF': 6, 'XGBoost': 0}`): ambiguity `16.5%`, 20-attr top-4 diff `66.7%`, #1 diff `15.3%`, Jaccard within `0.8424` vs cross `None`.
- `eps=0.02` (13 models `{'LR': 0, 'RF': 12, 'XGBoost': 1}`): ambiguity `30.0%`, 20-attr top-4 diff `91.5%`, #1 diff `27.7%`, Jaccard within `0.8285` vs cross `0.6254`.
