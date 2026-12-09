# Reproduction

## Requirements

* Python 3.11 or later, [uv](https://docs.astral.sh/uv/) (the lock file pins every package).
* For the comment documents: `pandoc` (3.x) and a XeLaTeX installation (TeX Live). Without
  them `make all` still produces every result, table and figure; `scripts/build_comment.py`
  then writes the rendered Markdown only.
* Optional: `docker build -t remotemon .` builds an image with all of the above and
  `docker run --rm -v "$PWD/results:/work/results" remotemon` runs `make all`.

## Steps

```
uv sync --all-extras --frozen        # environment (make env)
uv run pytest                        # tests (make test)
make all                             # experiments, tables, figures, comment, attachment
```

`make all` executes, in order:

1. `scripts/fetch_data.py --verify-only`: checks the SHA-256 of every raw input listed in
   `data/MANIFEST.yaml` that is present. The pipeline reads only the transcribed tables and
   the configuration, so absent raw documents do not stop the run; `scripts/fetch_data.py`
   without the flag downloads them (Regulations.gov attachments may need a browser download,
   as explained in the script).
2. `python -m remotemon.pipeline run --config configs/paper.yaml`: experiments E1–E7 to
   `results/experiments/*.json` with provenance sidecars, tables to `results/tables/`.
3. `python figures/make_all.py --config configs/paper.yaml`: Figures 1–8 (PDF and PNG) to
   `results/figures/` with captions and sidecars.
4. `python scripts/build_comment.py --config configs/paper.yaml`: `comment/comment.docx`,
   `comment/comment.pdf`, `comment/attachment_technical.pdf` and
   `results/summary/values.json` (every number quoted in the documents).

`make quick` runs the same chain with `configs/quick.yaml` (fewer architectures, grid
points, trajectories and Sobol samples) into `results/quick/`; it is what continuous
integration runs.

## Expected runtimes

Measured on a 10-core Apple-silicon laptop (configuration `configs/paper.yaml`,
seed 20261209); the wall-clock times are recorded in `results/summary/run.json`.

| Step | Time |
|---|---|
| E1 architectures (32 exact evaluations, 4 simulation verifications) | about 3 min |
| E2 repair access (8 scenarios, 32 response-surface points) | about 2 min |
| E3 data access (27 exact and 27 simulation runs) | about 1 min |
| E4 inspection (20 exact, 10 simulation runs) | under 1 min |
| E5 shut-off PFD | under 1 min |
| E6 grouped Sobol (24,576 exact evaluations on all cores) | about 10 to 25 min (23 min in the recorded run, while other processes were competing for cores) |
| E7 anomaly duration (40 exact, 9 simulation runs) | about 3 min |
| Figures and documents | about 1 min |

Total: about 25 to 40 minutes. `make quick` takes a few minutes. The largest exact
chain (architecture A8 with a transient anomaly) has about 20,000 states and needs about
50,000 uniformization terms for a two-year horizon.

## Determinism

All random numbers come from `numpy.random.Generator` instances seeded from the
configuration seed through `SeedSequence.spawn`; the simulation results do not depend on
the number of worker processes. The Sobol sample uses SALib's seeded Sobol' sequence.
Re-running `make all` with the same configuration reproduces every number in
`results/summary/values.json`.
