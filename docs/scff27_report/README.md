# Super Bells SCFF27 Phase D draft

**Status** ? Revised Springer LNCS review draft. The report includes three vector figures and two separate crops of the archived DApp capture. The scoring crop ends at the output panel headings, where the original capture cuts off. See [TASK_ALLOCATION.md](TASK_ALLOCATION.md) for the 6-member contribution breakdown. The source uses Springer’s LaTeX proceedings class `llncs.cls` v2.25 and `splncs04.bst`. [SCFF27 submission instructions](https://scff.vsb.cz/en/submit-paper/) · [Springer proceedings template](https://link.springer.com/series/558/information-for-authors-and-editors)

## Build

Run from this directory. The source ZIP contains the TeX entrypoint, BibTeX database, compiled bibliography, Springer style files, vector figures, screenshot crops, and figure descriptions.

```sh
pdflatex main.tex
bibtex main
pdflatex main.tex
pdflatex main.tex
```

The review PDF was compiled locally with Tectonic 0.17.0, including its integrated BibTeX pass. Regenerate the three graphics from the repository root with Python and Matplotlib using `python docs/scff27_report/build_figures.py`. The script reads archived summaries and writes only the report figures.

## Evidence map

The evidence snapshot is [commit `6394e69`](https://github.com/HungVi2907/final_project_blockchain/tree/6394e697f51655be7cc839371841a4a2bb72a448). Phase A artifacts entered the repository at [`f9dec7f`](https://github.com/HungVi2907/final_project_blockchain/commit/f9dec7f), Phase B artifacts and runner scripts at [`0ec71cc`](https://github.com/HungVi2907/final_project_blockchain/commit/0ec71cc), and Phase C artifacts and runner scripts at [`462ed97`](https://github.com/HungVi2907/final_project_blockchain/commit/462ed97). These commits identify the checked-in packages. The Git fields inside the archived B and C manifests identify earlier working-tree bases.

| Manuscript location | Evidence and audit notes |
| --- | --- |
| Setting, E1 and locked baselines | The sample size, encoded features, splits, label, background and checksums are in the [HELOC data card](../../data/cards/heloc.md) and [configuration](../../config.yaml). Read the `test` rows and `average_precision` column of the [locked metrics](../../final_prediction_results/datasets/fico_heloc_standard_v1/metrics.csv). The selection rule is in [selection.json](../../final_prediction_results/datasets/fico_heloc_standard_v1/selection.json). The four paired intervals are in the [archived paired contrasts](../../results/raw/HELOC_standard_v1/Tab_T1-01_retrained_paired.csv). |
| RQ1, E2 cohort and rank definition | Compare the [candidate summary](../../results/rashomon_summary.json), [deduplicated table](../../results/rashomon_set_dedup.csv), [SHAP audit](../../results/e3_shap_audit.json) and [E3 rank code](../../scripts/run_e3_rq1_analysis.py). Archived set sizes before deduplication are 31/73/107. Audit reruns gave 43/77/105 under the current environment and 25/71/100 under the archived environment, also before deduplication. The manuscript uses the archived fits and signed ranking. |
| Fig. 1, Table 1 and RQ1 comparisons | In the [E3 summary](../../results/e3_rq1_summary.json), use `results_by_epsilon`, both `predictive_multiplicity` entries, `features_43_k4` and `concepts_14_k4`. For denied-by-any, count `any_topk_set_diff` in the [per-profile table](../../results/e3_rq1_per_applicant.csv) at `granularity = features_43`. Unanimous numerators are uniquely recovered from each cohort size and its four-decimal archived rate. The largest-set Jaccard and union values use `unanimously_denied`. [Frozen package](../../results/PHASE_B_G2_MANIFEST.json) |
| Fig. 2 and RQ2 | The [background sensitivity table](../../results/e4_rq2_background_sensitivity.csv) and [E4 summary](../../results/e4_rq2_summary.json) record cohorts, means and the permutation check. The [displacement table](../../results/e4_rq2_biased_background.csv) records eligible profiles, counts and TV budgets. The feature-level denominators are 418 for `NoDelqEver` and 405 for `ExternalRiskEstimate_geq_80`. The grouped external risk estimate at TV 0.50 uses 549 eligible profiles. [E4 implementation](../../scripts/run_e4_rq2.py) |
| Fig. 3, RQ3 and Sepolia deployment | Compare the [pre-commitment and Merkle implementation](../../src/credit_audit/precommit.py) with the [V2 contract](../../contracts/PreCommittedDecisionRegistry.vy). The [threat analysis](../../results/e5_rq3_threat_reduction.csv) applies a single-configuration policy. The [24 audit cases](../../results/e5_rq3_bg_audit.csv) are targeted weighted backgrounds. The [Sepolia V2 manifest](https://github.com/HungVi2907/final_project_blockchain/blob/e03f24b/deployments/sepolia_v2.json) identifies the later configuration registration. |
| Gas results (Table 5) and legacy integrity check | The [E6 gas summary](../../results/e6_gas_summary.json) and [180 gas measurements](../../results/e6_gas_cancun_vs_amsterdam.csv) record forks, contracts, operations and gas. Root gas per decision divides median root transaction gas by batch size. The inclusive columns add the fork’s configuration-write median first. The [Sepolia archive](../../results/raw/T5-02_sepolia_latency/) has 30 successful `register` receipts from `window-1` and `window-2`, with median gas of 351,367. The brief integrity check is from [T1-02](../../results/raw/T1-02_paired_integrity/summary.json). [Frozen package](../../results/PHASE_C_G3_MANIFEST.json) |
| Multi-dataset generalization (4 benchmarks) | The [E8 summary](../../results/e8_multidataset_rq1_rq2_summary.json), [E8 RQ1 table](../../results/e8_multidataset_rq1_summary.csv), [E8 RQ2 table](../../results/e8_multidataset_rq2_summary.csv), and [final locked predictions](../../final_prediction_results/README.md) record all four datasets (`fico_heloc_standard_v1`, `german_uci144`, `taiwan_uci350`, `givemecredit`). [Modal runner](../../scripts/modal_run_e8.py) |

## Reference audit

The BibTeX entries use publisher, proceedings, regulator, dataset, standards or archival records. Citation keys resolve in both directions between the manuscript and bibliography. The U.S. regulatory source is the official interpretation of Regulation B. The EU date comes from the enacted amendment. The two arXiv records are identified as such. Fields such as issue, page range and DOI are omitted where the cited record does not supply them.

The local BibTeX audit found 23 cited entries, zero unresolved keys, and zero duplicates. A database-only bibsleuth run returned 20 verified, one likely and two unverified matches. Manual checks retained Fisher’s JMLR publication and Laberge’s ICLR publication over the unrelated database matches, and retained Krishna’s TMLR version over an earlier preprint suggestion. The publication records for all three are linked below.

| BibTeX keys | Records checked |
| --- | --- |
| `cfpb-regb`, `eu-ai-act`, `eu-omnibus` | [CFPB Official Interpretation, § 1002.9(b)(2)](https://www.consumerfinance.gov/rules-policy/regulations/1002/2026-07-21/interp-9/), [Regulation 2024/1689, Annex III](https://eur-lex.europa.eu/eli/reg/2024/1689/oj), [Regulation 2026/1744, Article 1(40)](https://eur-lex.europa.eu/eli/reg/2026/1744/oj/eng/pdf#page=35). |
| `fisher2019`, `marx2020`, `black2022` | [JMLR](https://jmlr.org/papers/v20/18-760.html), [PMLR](https://proceedings.mlr.press/v119/marx20a.html), [official FAccT paper](https://facctconference.org/static/pdfs_2022/facct22-3533149.pdf) and [Crossref](https://api.crossref.org/works/10.1145/3531146.3533149). |
| `lundberg2017`, `lundberg2020`, `krishna2024`, `hwang2026`, `cheon2025` | [NeurIPS proceedings](https://proceedings.neurips.cc/paper_files/paper/2017/hash/8a20a8621978632d76c43dfd28b67767-Abstract.html), [PubMed record for the Nature paper](https://pubmed.ncbi.nlm.nih.gov/32607472/), [TMLR publication metadata](https://dblp1.uni-trier.de/rec/journals/tmlr/KrishnaHG0JL24.html), [Hwang arXiv v3](https://arxiv.org/abs/2601.12654v3), [ICLR proceedings](https://proceedings.iclr.cc/paper_files/paper/2025/hash/6662eaf34893d9827ddf60c29e9ad6af-Abstract-Conference.html). |
| `aivodji2019`, `slack2020`, `laberge2023`, `liang2017`, `sachan2025` | [PMLR Fairwashing](https://proceedings.mlr.press/v97/aivodji19a.html), [ACM DOI metadata for Slack et al.](https://api.crossref.org/works/10.1145/3375627.3375830), [published ICLR paper](https://openreview.net/attachment?id=J4mJjotSauh&name=pdf) and [institutional metadata](https://pure.etsmtl.ca/en/publications/fool-shap-with-stealthily-biased-sampling/), [IEEE DOI metadata for ProvChain](https://api.crossref.org/works/10.1109/CCGRID.2017.8), [Sachan and Fickett arXiv record](https://arxiv.org/abs/2512.00142). |
| `nist-shs`, `merkle1988`, `silva-eip8037`, `ethereum-glamsterdam`, `german-uci` | [NIST FIPS 180-4](https://nvlpubs.nist.gov/nistpubs/fips/nist.fips.180-4.pdf), [Springer DOI metadata for Merkle](https://api.crossref.org/works/10.1007/3-540-48184-2_32), [EIP-8037](https://eips.ethereum.org/EIPS/eip-8037), [Ethereum Foundation testnet announcement](https://blog.ethereum.org/2026/09/17/glamsterdam-testnet-announcement), [UCI dataset](https://archive.ics.uci.edu/dataset/144/statlog+german+credit+data). |
| `superbells-archive`, `superbells-v2` | [Frozen experiment checkout](https://github.com/HungVi2907/final_project_blockchain/tree/6394e697f51655be7cc839371841a4a2bb72a448), [tracked V2 deployment manifest](https://github.com/HungVi2907/final_project_blockchain/blob/e03f24b/deployments/sepolia_v2.json). |

## Author review before submission

- Confirm names, order, institutional affiliation and the corresponding author’s contact.
- Confirm contributions, funding, acknowledgments, competing interests and the AI-use disclosure. The draft uses the prior project report’s author list and leaves declarations pending where facts have not been established.
- Resolve the E2 regeneration discrepancy and the treatment of profiles with fewer than four positive contributions before treating RQ1 as fully reproduced. This draft reports the archived, fixed-size signed-attribution estimates.

## Preparation software

The draft used the scientific-writing and citation-management workflows described by Timothy Kassis, Vinayak Agarwal, Yuhuan He, Darshil Patel and Aubrey M. Brueckner, *Scientific Agent Skills: A Library of Procedural Knowledge for Research Agents* (2026). [arXiv:2609.00065](https://arxiv.org/abs/2609.00065)
