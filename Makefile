# Raw XML, Parquet and the row-level dataset live outside the repo, in ../roll-call-internal by default.
DATA ?= $(CURDIR)/../roll-call-internal
PY = .venv/bin/python
LGB = .venv/lib/python3.12/site-packages/lightgbm/lib/lib_lightgbm.dylib

.PHONY: env check filings download parse panel dataset baseline power freeze test-open monitor site

env:
	uv venv -p 3.12 .venv && uv pip install --python $(PY) -r requirements.txt
	@# macOS has no libomp by default: point LightGBM at the copy inside the scikit-learn wheel.
	@if [ "$$(uname)" = Darwin ]; then \
	  install_name_tool -add_rpath @loader_path/../../sklearn/.dylibs $(LGB) 2>/dev/null; \
	  codesign -f -s - $(LGB); fi

check:
	.venv/bin/ruff check . && $(PY) -m pytest -q

filings:          # needs SEC_USER_AGENT="name contact@address"
	$(PY) -m rollcall.fetch filings

download:         # needs SEC_USER_AGENT
	$(PY) -m rollcall.fetch download "$(DATA)/raw"

parse:
	$(PY) -m rollcall.parse "$(DATA)/raw" "$(DATA)/parquet" artefacts/parse_log.json

panel:
	$(PY) -m rollcall.panel "$(DATA)/parquet" "$(DATA)/panel.duckdb"
	$(PY) -m rollcall.outcomes "$(DATA)/parquet" "$(DATA)/panel.duckdb"

dataset:
	$(PY) -m rollcall.split "$(DATA)/parquet" "$(DATA)/dataset_sealed.parquet"

baseline:
	$(PY) -m rollcall.baseline "$(DATA)/dataset_sealed.parquet"

power:
	$(PY) -m rollcall.power "$(DATA)/dataset_sealed.parquet"

freeze:
	$(PY) -m rollcall.model "$(DATA)/dataset_sealed.parquet" "$(DATA)/model.txt"

test-open:        # runs once; refuses if holdout_result.json exists
	$(PY) -m rollcall.evaluate "$(DATA)/parquet"

monitor:
	$(PY) -m rollcall.monitor "$(DATA)/parquet"

site:
	$(PY) -m rollcall.render
