"""E4: inspection frequency, with and without instrument observability."""

from __future__ import annotations

import time
from typing import Any

from remotemon.experiments.common import Context, des_payload, exact_payload


def run(ctx: Context) -> dict[str, Any]:
    cfg = ctx.cfg
    e4 = cfg.experiments.e4
    t_start = time.time()
    chain = ctx.chain(e4.architecture, e4.access_scenario)
    base_ov = ctx.oversight(chain)
    rows: list[dict[str, Any]] = []
    seeds = ctx.seed_seq.spawn(len(e4.inspection_periods_days) * len(e4.anomalies))
    k = 0
    for period_d in e4.inspection_periods_days:
        ov = base_ov.with_(inspection_h=period_d * 24.0)
        ev = ctx.evaluator(chain, ov)
        for an in e4.anomalies:
            a = ctx.anomaly(an)
            r_full = ev.evaluate(a)
            r_insp = ev.evaluate(a.without_instruments())
            s = ctx.simulate(chain, ov, a, ev.t_grid, e4.des, seeds[k])
            k += 1
            rows.append(
                {
                    "inspection_period_days": period_d,
                    "anomaly": an,
                    "exact_full_chain": exact_payload(r_full),
                    "exact_inspection_only": exact_payload(r_insp),
                    "des_full_chain": des_payload(s),
                }
            )
    return {
        "experiment": "E4",
        "architecture": e4.architecture,
        "access_scenario": e4.access_scenario,
        "hypothetical": True,
        "rows": rows,
        "seconds": time.time() - t_start,
    }
