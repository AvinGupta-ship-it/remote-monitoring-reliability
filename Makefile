# Single-command reproduction (Section 2.1.1 of the project manual).
#   make all    : full configuration (configs/paper.yaml): results, tables, figures, comment
#   make quick  : reduced configuration (configs/quick.yaml) for continuous integration
UV ?= uv
RUN = $(UV) run
CONFIG ?= configs/paper.yaml
QUICK_CONFIG ?= configs/quick.yaml

.PHONY: all quick env data test lint typecheck refs experiments figures comment clean

all: env data experiments figures comment

quick: env data
	$(RUN) python -m remotemon.pipeline run --config $(QUICK_CONFIG)
	$(RUN) python figures/make_all.py --config $(QUICK_CONFIG)

env:
	$(UV) sync --all-extras --frozen

data:
	$(RUN) python scripts/fetch_data.py --verify-only

experiments:
	$(RUN) python -m remotemon.pipeline run --config $(CONFIG)

figures:
	$(RUN) python figures/make_all.py --config $(CONFIG)

comment: figures
	$(RUN) python scripts/build_comment.py --config $(CONFIG)

test:
	$(RUN) pytest

lint:
	$(RUN) ruff check src tests scripts figures
	$(RUN) ruff format --check src tests scripts figures

typecheck:
	$(RUN) mypy src

refs:
	$(RUN) python scripts/check_refs.py comment/references.bib

clean:
	rm -rf results/experiments results/figures comment/_build
