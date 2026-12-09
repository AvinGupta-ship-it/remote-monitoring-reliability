"""E1: architecture catalogue A1-A8 and CTMC-DES verification."""

from __future__ import annotations

import time
from typing import Any

import numpy as np

from remotemon.experiments.common import Context, convergence_table, des_payload, exact_payload
from remotemon.sis import pfd_1oo1


def run(ctx: Context) -> dict[str, Any]:
    cfg = ctx.cfg
    e1 = cfg.experiments.e1
    sis = cfg.sis
    pfd = pfd_1oo1(sis.lambda_du, sis.proof_test_interval, sis.p_demand)
    results: list[dict[str, Any]] = []
    t_start = time.time()
    for aid in e1.architectures:
        chain = ctx.chain(aid, e1.access_scenario)
        ev = ctx.evaluator(chain)
        for an in e1.anomalies:
            t0 = time.time()
            r = ev.evaluate(ctx.anomaly(an))
            results.append(
                {
                    "architecture": aid,
                    "anomaly": an,
                    "exact": exact_payload(r, pfd),
                    "seconds": time.time() - t0,
                }
            )
    verification: list[dict[str, Any]] = []
    seeds = ctx.seed_seq.spawn(len(e1.verification_architectures) * len(e1.verification_anomalies))
    k = 0
    for aid in e1.verification_architectures:
        chain = ctx.chain(aid, e1.access_scenario)
        ov = ctx.oversight(chain)
        ev = ctx.evaluator(chain, ov)
        for an in e1.verification_anomalies:
            a = ctx.anomaly(an)
            r = ev.evaluate(a)
            s = ctx.simulate(chain, ov, a, ev.t_grid, e1.des, seeds[k])
            k += 1
            diff_op = np.abs(r.f_op - s.f_op)
            diff_reg = np.abs(r.f_reg - s.f_reg)
            z_op = diff_op / np.maximum(s.se_f_op, 1e-12)
            z_reg = diff_reg / np.maximum(s.se_f_reg, 1e-12)
            verification.append(
                {
                    "architecture": aid,
                    "anomaly": an,
                    "exact": exact_payload(r, pfd),
                    "des": des_payload(s),
                    "max_abs_diff_op": float(diff_op.max()),
                    "max_abs_diff_reg": float(diff_reg.max()),
                    "max_z_op": float(z_op[s.se_f_op > 0].max()) if np.any(s.se_f_op > 0) else 0.0,
                    "max_z_reg": float(z_reg[s.se_f_reg > 0].max()) if np.any(s.se_f_reg > 0) else 0.0,
                    "convergence_24h": convergence_table(s, 24.0),
                    "convergence_30d": convergence_table(s, 720.0),
                }
            )
    return {
        "experiment": "E1",
        "access_scenario": e1.access_scenario,
        "hypothetical": True,
        "pfd_1oo1": pfd,
        "architectures": {a: cfg.architectures[a].model_dump() for a in e1.architectures},
        "anomalies": {a: cfg.anomalies[a].model_dump() for a in e1.anomalies},
        "results": results,
        "verification": verification,
        "seconds": time.time() - t_start,
    }
