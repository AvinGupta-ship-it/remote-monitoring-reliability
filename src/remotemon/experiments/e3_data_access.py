"""E3: regulator data-access protocol and review cadence."""

from __future__ import annotations

import time
from typing import Any

from remotemon.experiments.common import Context, des_payload, exact_payload


def ratio_to_report_only(grid: list[dict[str, Any]], key: str = "q95_reg_h") -> None:
    """Attach ``<key>_ratio_to_report_only``: the value divided by the report-only value at the same compliance."""
    ref: dict[float, float | None] = {}
    for g in grid:
        if g["access_mode"] == "none":
            ref.setdefault(g["report_compliance"], g["exact"]["metrics"][key])
    for g in grid:
        q = g["exact"]["metrics"][key]
        r = ref.get(g["report_compliance"])
        g[f"{key}_ratio_to_report_only"] = (q / r) if (q and r) else None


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
            # latency conditional on no 24-hour report: the compliance draw is independent of every
            # other part of the chain, so the conditional law is the law with compliance zero
            ov0 = base_ov.with_(
                access_mode=mode,
                regulator_review_h=period_d * 24.0,
                submission_period_h=period_d * 24.0,
                report_compliance=0.0,
            )
            r0 = ctx.evaluator(chain, ov0).evaluate(anomaly)
            no_report = exact_payload(r0, with_curves=False)
            for pc in e3.report_compliance:
                ov = ov0.with_(report_compliance=pc)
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
                        "exact_no_report": no_report,
                        "des": des_payload(s),
                    }
                )
    ratio_to_report_only(grid, "q95_reg_h")
    ratio_to_report_only(grid, "q90_reg_h")
    return {
        "experiment": "E3",
        "architecture": e3.architecture,
        "anomaly": e3.anomaly,
        "access_scenario": e3.access_scenario,
        "hypothetical": True,
        "grid": grid,
        "seconds": time.time() - t_start,
    }
