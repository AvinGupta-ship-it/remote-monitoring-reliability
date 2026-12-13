# remote-monitoring-reliability

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25147131.svg)](https://doi.org/10.5281/zenodo.25147131)

Stochastic reliability model of monitoring, telemetry, inspection and reporting chains at
remote geologic CO2 injection (UIC Class VI) facilities: time-to-awareness distributions,
unavailability and missed-reporting probabilities for a catalog of monitoring
architectures, repair-access scenarios and oversight arrangements, with a grouped
variance-based sensitivity analysis. The repository also builds a public comment on the
EPA proposed rule "Alaska Underground Injection Control (UIC) Program; Class VI Primacy"
(91 FR 68091, docket EPA-HQ-OW-2026-4588) and its technical attachment.

All scenario parameters not taken from a cited source are hypothetical and labeled as
such in the configuration files, tables, figure captions and text. No claim is made
about any real facility.

## Installation

Python 3.11 or later and [uv](https://docs.astral.sh/uv/):

```
uv sync --all-extras --frozen
```

A `Dockerfile` reproduces the environment including pandoc and XeLaTeX for the
comment documents.

## Reproduction

```
make all      # experiments E1-E7, tables, figures, comment and attachment (about 1 hour)
make quick    # reduced configuration for continuous integration (a few minutes)
make test     # unit, property, validation and regression tests
make lint typecheck refs
```

`make all` runs `python -m remotemon.pipeline run --config configs/paper.yaml`, then the
figure scripts in `figures/` and `scripts/build_comment.py`. Outputs are written under
`results/` with a JSON provenance sidecar (git commit, configuration hash, input
checksums, package versions, seed) next to every file. See `docs/reproduction.md` for
expected runtimes.

## Layout

```
configs/        experiment configurations (YAML, pydantic-validated)
data/           MANIFEST.yaml, raw downloads (fetched by scripts/fetch_data.py), transcribed tables
src/remotemon/  library: components, architecture, markov, des, sis, metrics, sensitivity, pipeline
scripts/        fetch_data.py, check_refs.py, build_comment.py
figures/        one script per figure
tests/          pytest and hypothesis tests
docs/           model.md, data.md, reproduction.md
comment/        comment and technical attachment sources, bibliography, built documents
results/        generated outputs (git-ignored except small summaries and tables)
```

## Citation

Gupta, A. (2026). remote-monitoring-reliability: time to awareness for monitoring-to-oversight
chains at remote CO2 injection facilities (v1.0.1). Zenodo. https://doi.org/10.5281/zenodo.25147131

The concept DOI 10.5281/zenodo.25147131 resolves to the latest archived release. Citation metadata is
in `CITATION.cff` and Zenodo deposit metadata in `.zenodo.json`. Code is BSD-3-Clause; text, figures
and derived data are CC BY 4.0.
