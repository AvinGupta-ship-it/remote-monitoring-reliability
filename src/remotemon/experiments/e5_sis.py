"""E5: automatic shut-off PFD versus proof-test interval and common-cause beta."""

from __future__ import annotations

import time
from typing import Any

import numpy as np

from remotemon.experiments.common import Context
from remotemon.sis import pfd_1oo1, pfd_1oo2, simulate_pfd


def run(ctx: Context) -> dict[str, Any]:
    cfg = ctx.cfg
    e5 = cfg.experiments.e5
    sis = cfg.sis
    t_start = time.time()
    curves: list[dict[str, Any]] = []
    for months in e5.proof_test_intervals_months:
        t_pt = months * 730.0
        row: dict[str, Any] = {
            "proof_test_months": months,
            "pfd_1oo1": pfd_1oo1(sis.lambda_du, t_pt, sis.p_demand),
            "pfd_1oo1_rate_only": pfd_1oo1(sis.lambda_du, t_pt),
            "pfd_1oo2": {},
        }
        for beta in e5.ccf_betas:
            row["pfd_1oo2"][str(beta)] = pfd_1oo2(sis.lambda_du, t_pt, beta, sis.p_demand)
        curves.append(row)
    checks: list[dict[str, Any]] = []
    seeds = ctx.seed_seq.spawn(2 * len(e5.proof_test_intervals_months))
    k = 0
    demand_rate = 1.0 / (24.0 * 30.0)  # one demand per month on average (simulation device only)
    for months in e5.proof_test_intervals_months:
        t_pt = months * 730.0
        for channels in (1, 2):
            reps = []
            for _ in range(e5.des_replicates):
                rng = np.random.default_rng(seeds[k].spawn(1)[0])
                reps.append(
                    simulate_pfd(
                        sis.lambda_du,
                        t_pt,
                        sis.ccf_beta,
                        channels,
                        e5.des_years,
                        demand_rate,
                        rng,
                        sis.p_demand,
                    )
                )
            k += 1
            pfd = float(np.mean([r.pfd for r in reps]))
            se = float(np.std([r.pfd for r in reps], ddof=1) / np.sqrt(len(reps)))
            formula = (
                pfd_1oo1(sis.lambda_du, t_pt, sis.p_demand)
                if channels == 1
                else pfd_1oo2(sis.lambda_du, t_pt, sis.ccf_beta, sis.p_demand)
            )
            checks.append(
                {
                    "proof_test_months": months,
                    "channels": channels,
                    "beta": sis.ccf_beta,
                    "pfd_formula": formula,
                    "pfd_simulated": pfd,
                    "se": se,
                    "demands": int(sum(r.demands for r in reps)),
                    "failures": int(sum(r.failures for r in reps)),
                }
            )
    return {
        "experiment": "E5",
        "lambda_du": sis.lambda_du,
        "p_demand": sis.p_demand,
        "hypothetical": True,
        "curves": curves,
        "checks": checks,
        "seconds": time.time() - t_start,
    }
