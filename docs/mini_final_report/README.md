# Super Bells mini final report

English Springer LNCS draft, prepared on 10 December 2026. The PDF has nine pages including references. The authors and affiliation follow the Week 5 report. The draft records the local working-tree basis and identifies the release metadata and author declarations requiring confirmation for submission.

## Build

Run in this directory with pdfLaTeX and BibTeX, or upload the source ZIP to Overleaf with `main.tex` as the main file.

```bash
pdflatex main.tex
bibtex main
pdflatex main.tex
pdflatex main.tex
```

## Evidence map

| Report content | Repository evidence |
| --- | --- |
| HELOC seven-seed AUC and German Credit robustness | [Per-fit CSV and summaries](../references/model_evaluation_2026-12-10/README.md) |
| LR background sensitivity | [800 explanation rows and 20 configurations](../references/heloc_shap_sensitivity_2026-12-10/README.md) |
| B0/B1/B2 and Anvil gas | [Five paired sets and 90 measured calls](../references/blockchain_evidence_2026-12-10/README.md) |
| Sepolia latency and end-to-end integration | [Receipts, journals and dashboard checks](../references/blockchain_evidence_2026-12-10/README.md) |
| Supplementary XGBoost selection | [Training report](../HELOC_STANDARD_TRAINING.md) |
| Supplementary TreeSHAP and local errors | [XAI report](../HELOC_RETRAINED_XAI_REPORT.md) |
| Paired AP contrast | [Week 5 archived contrast](../../tmp/pdfs/week5/report/results/tables/Tab_T1-01_retrained_paired.csv) |

The source ZIP contains the LNCS class, bibliography style, bibliography, compiled bibliography and report source. Evidence is linked to the repository and remains in its existing directories.
