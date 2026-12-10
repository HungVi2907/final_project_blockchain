# Super Bells IS355 Week 5 Report

Upload this ZIP as a new Overleaf project. Select **pdfLaTeX** as the compiler and **main.tex** as the main document. The report uses the course Week 5 LNCS scaffold and Springer `llncs` v2.25 with `splncs04`. Its local PDF was built using pdfLaTeX and BibTeX.

## Regenerate evidence tables and figures

From the project directory, install the result-only dependencies with `python -m pip install -r requirements-results.txt`. Run `python scripts/build_results.py` (or `make results`). This rebuilds the quantitative tables and figures included by `main.tex`. Table layout and interpretation tables in the article are authored in LaTeX. PDF plots are vectors and PNG plots are 300 dpi.

The bundled evidence includes test predictions with split positions, three error explanations, public transaction records, the immutable journal from the measured Sepolia window, one local JUnit replay, and summaries or logs for the registered runs. `results/RESULTS_MANIFEST.csv` maps the paper's result codes to inputs and regeneration. Raw per-seed HELOC training and audit sets and profile-level LR sensitivity observations are unavailable in this copy. The package does not reconstruct missing observations from aggregate values.

## Code revision and submission status

The public project URL cited in the paper is https://github.com/HungVi2907/final_project_blockchain. The local working tree is based on `6a7b37f`. This base hash is not evidence of a frozen revision for every experiment. The local archive has no `v1.0-report` tag or release. The team should confirm final author credit and disclosure, publish the authorized source and release, and recompile on Overleaf before handing in the submission. The current package includes neither raw borrower features nor deployment signing material.
