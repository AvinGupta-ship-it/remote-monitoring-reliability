"""E6: grouped Sobol sensitivity analysis on the exact evaluator."""

from __future__ import annotations

import os
import time
from typing import Any

from remotemon.experiments.common import Context
from remotemon.sensitivity import run_sobol


def run(ctx: Context) -> dict[str, Any]:
    cfg = ctx.cfg
    e6 = cfg.experiments.e6
    t_start = time.time()
    workers = e6.workers if e6.workers > 0 else (os.cpu_count() or 1)
    # one BLAS thread per worker process: the evaluations are small and run in parallel
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    seed = int(ctx.seed_seq.spawn(1)[0].generate_state(1)[0] % (2**31 - 1))
    res = run_sobol(cfg, seed, workers=workers)
    return {
        "experiment": "E6",
        "hypothetical": True,
        "base_architecture": e6.base_architecture,
        "anomaly": e6.anomaly,
        "n_samples": res.n_samples,
        "n_evaluations": res.n_evaluations,
        "parameters": [p.model_dump() for p in e6.parameters],
        "groups": sorted(set(res.groups)),
        "outputs": res.outputs,
        "responses_summary": {
            "min": res.responses.min(axis=0).tolist(),
            "max": res.responses.max(axis=0).tolist(),
            "mean": res.responses.mean(axis=0).tolist(),
        },
        "seconds": time.time() - t_start,
    }
