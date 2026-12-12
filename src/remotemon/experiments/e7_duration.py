"""E7: transient versus persistent anomaly durations and missed detection."""

from __future__ import annotations

import time
from typing import Any

from remotemon.config import DESSpec
from remotemon.experiments.common import Context, des_payload, exact_payload
from remotemon.oversight import AnomalyParams


def run(ctx: Context) -> dict[str, Any]:
    cfg = ctx.cfg
    e7 = cfg.experiments.e7
    t_start = time.time()
    rows: list[dict[str, Any]] = []
    seeds = ctx.seed_seq.spawn(len(e7.architectures))
    # like-for-like verification run: the evaluator's own distributions (Erlang signal durations,
    # exponential repairs, phase-type schedule residuals)
    des_match = DESSpec(
        trajectories=e7.des.trajectories,
        horizon=e7.des.horizon,
        warmup=e7.des.warmup,
        anomalies_per_trajectory=e7.des.anomalies_per_trajectory,
        timers="phase_type",
        repairs="markov",
    )
    t_max = e7.t_max if e7.t_max is not None else cfg.numerics.t_max
    for k, aid in enumerate(e7.architectures):
        chain = ctx.chain(aid, e7.access_scenario)
        ov = ctx.oversight(chain)
        ev = ctx.evaluator(chain, ov, t_max=t_max)
        child = seeds[k].spawn(2 * len(e7.durations_hours))
        for j, d in enumerate(e7.durations_hours):
            a = AnomalyParams(f"transient_{d:g}h", f"transient anomaly, {d:g} h", tuple(e7.sensors), False, d)
            r = ev.evaluate(a)
            entry: dict[str, Any] = {
                "architecture": aid,
                "duration_h": d,
                "exact": exact_payload(r, with_curves=False),
            }
            if aid == e7.architectures[0]:
                s_match = ctx.simulate(chain, ov, a, ev.t_grid, des_match, child[2 * j])
                s_fixed = ctx.simulate(chain, ov, a, ev.t_grid, e7.des, child[2 * j + 1])
                entry["des_verification"] = des_payload(s_match, with_curves=False)
                entry["des_fixed_duration"] = des_payload(s_fixed, with_curves=False)
            rows.append(entry)
        a_p = AnomalyParams("persistent", "persistent anomaly", tuple(e7.sensors), True, None)
        r = ev.evaluate(a_p)
        rows.append({"architecture": aid, "duration_h": None, "exact": exact_payload(r, with_curves=False)})
    return {
        "experiment": "E7",
        "hypothetical": True,
        "sensors": e7.sensors,
        "access_scenario": e7.access_scenario,
        "t_max_h": t_max,
        "rows": rows,
        "seconds": time.time() - t_start,
    }
