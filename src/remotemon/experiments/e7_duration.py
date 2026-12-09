"""E7: transient versus persistent anomaly durations and missed detection."""

from __future__ import annotations

import time
from typing import Any

from remotemon.experiments.common import Context, des_payload, exact_payload
from remotemon.oversight import AnomalyParams


def run(ctx: Context) -> dict[str, Any]:
    cfg = ctx.cfg
    e7 = cfg.experiments.e7
    t_start = time.time()
    rows: list[dict[str, Any]] = []
    seeds = ctx.seed_seq.spawn(len(e7.architectures))
    for k, aid in enumerate(e7.architectures):
        chain = ctx.chain(aid, e7.access_scenario)
        ov = ctx.oversight(chain)
        ev = ctx.evaluator(chain, ov)
        child = seeds[k].spawn(len(e7.durations_hours))
        for j, d in enumerate(e7.durations_hours):
            a = AnomalyParams(f"transient_{d:g}h", f"transient anomaly, {d:g} h", tuple(e7.sensors), False, d)
            r = ev.evaluate(a)
            entry: dict[str, Any] = {
                "architecture": aid,
                "duration_h": d,
                "exact": exact_payload(r, with_curves=False),
            }
            if aid == e7.architectures[0]:
                s = ctx.simulate(chain, ov, a, ev.t_grid, e7.des, child[j])
                entry["des"] = des_payload(s, with_curves=False)
            rows.append(entry)
        a_p = AnomalyParams("persistent", "persistent anomaly", tuple(e7.sensors), True, None)
        r = ev.evaluate(a_p)
        rows.append({"architecture": aid, "duration_h": None, "exact": exact_payload(r, with_curves=False)})
    return {
        "experiment": "E7",
        "hypothetical": True,
        "sensors": e7.sensors,
        "access_scenario": e7.access_scenario,
        "rows": rows,
        "seconds": time.time() - t_start,
    }
