"""E3: regulator data-access protocol and review cadence."""

from __future__ import annotations

import time
from typing import Any

from remotemon.experiments.common import Context, des_payload, exact_payload


def run(ctx: Context) -> dict[str, Any]:
    cfg = ctx.cfg
    e3 = cfg.experiments.e3
    t_start = time.time()
    chain = ctx.chain(e3.architecture, e3.access_scenario)
    base_ov = ctx.oversight(chain)
    anomaly = ctx.anomaly(e3.anomaly)
    grid: list[dict[str, Any]] = []
    n_runs = len(e3.access_modes) * len(e3.regulator_review_periods_days) * len(e3.report_compliance)
    seeds = ctx.seed_seq.spawn(n_runs)
    k = 0
    for mode in e3.access_modes:
        for period_d in e3.regulator_review_periods_days:
            for pc in e3.report_compliance:
                ov = base_ov.with_(
                    access_mode=mode,
                    regulator_review_h=period_d * 24.0,
                    submission_period_h=period_d * 24.0,
                    report_compliance=pc,
                )
                ev = ctx.evaluator(chain, ov)
                r = ev.evaluate(anomaly)
                s = ctx.simulate(chain, ov, anomaly, ev.t_grid, e3.des, seeds[k])
                k += 1
                grid.append(
                    {
                        "access_mode": mode,
                        "review_period_days": period_d,
                        "report_compliance": pc,
                        "exact": exact_payload(r),
                        "des": des_payload(s),
                    }
                )
    ref = (
        next(g for g in grid if g["access_mode"] == "none" and g["report_compliance"] == e3.report_compliance[0])
        if "none" in e3.access_modes
        else grid[0]
    )
    ref_q95 = ref["exact"]["metrics"]["q95_reg_h"]
    for g in grid:
        q = g["exact"]["metrics"]["q95_reg_h"]
        g["q95_ratio_to_report_only"] = (q / ref_q95) if (q and ref_q95) else None
    return {
        "experiment": "E3",
        "architecture": e3.architecture,
        "anomaly": e3.anomaly,
        "access_scenario": e3.access_scenario,
        "hypothetical": True,
        "grid": grid,
        "seconds": time.time() - t_start,
    }
