# Regenerate every table and figure from results/raw/ with one command:  make results
# Replace the EXAMPLE_* lines with your own scenarios. Keep one line per output.
PY ?= python

results: tables figures

tables:
	$(PY) scripts/aggregate.py runs    results/raw/EXAMPLE_T1-01_runs.csv --baseline baseline
	$(PY) scripts/aggregate.py gas     results/raw/EXAMPLE_T5-01_gas.csv --gas-price-gwei 20
	$(PY) scripts/aggregate.py latency results/raw/EXAMPLE_T5-02_latency.csv

figures:
	$(PY) scripts/make_figures.py runs    results/raw/EXAMPLE_T1-01_runs.csv --metric pr_auc --baseline baseline
	$(PY) scripts/make_figures.py gas     results/raw/EXAMPLE_T5-01_gas.csv
	$(PY) scripts/make_figures.py latency results/raw/EXAMPLE_T5-02_latency.csv

example-data:
	$(PY) scripts/make_example_data.py

.PHONY: results tables figures example-data
