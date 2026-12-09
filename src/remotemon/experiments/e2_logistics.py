"""E2: repair-access scenarios and response surfaces over closure fraction and duration."""

from __future__ import annotations

import math
import time
from typing import Any

from remotemon.config import AccessScenarioSpec, AccessStateSpec
from remotemon.experiments.common import Context, exact_payload


def closure_scenario(fraction: float, duration_days: float, access_h: float = 12.0) -> AccessScenarioSpec:
    """Two-state hypothetical scenario with the given closure fraction and mean closure length."""
    dur = duration_days * 24.0
    if fraction <= 0:
        states = [AccessStateSpec(name="open", mean_sojourn=math.inf, access_time=access_h, accessible=True)]
    else:
        open_mean = dur * (1.0 - fraction) / fraction
        states = [
            AccessStateSpec(name="open", mean_sojourn=open_mean, access_time=access_h, accessible=True),
            AccessStateSpec(name="closed", mean_sojourn=dur, access_time=access_h, accessible=False),
        ]
    return AccessScenarioSpec(
        label=f"closure fraction {fraction:.2f}, mean closure {duration_days:g} d (hypothetical)",
        hypothetical=True,
        states=states,
    )


def run(ctx: Context) -> dict[str, Any]:
    cfg = ctx.cfg
    e2 = cfg.experiments.e2
    t_start = time.time()
    anomaly = ctx.anomaly(e2.anomaly)
    scen: list[dict[str, Any]] = []
    for aid in e2.architectures:
        for sid in e2.scenarios:
            chain = ctx.chain(aid, sid)
            r = ctx.evaluator(chain).evaluate(anomaly)
            scen.append(
                {
                    "architecture": aid,
                    "scenario": sid,
                    "label": cfg.access_scenarios[sid].label,
                    "exact": exact_payload(r),
                }
            )
    surface: list[dict[str, Any]] = []
    for aid in sorted({e2.surface_architecture, *e2.architectures}):
        for f in e2.closure_fraction_grid:
            for d in e2.closure_duration_grid_days:
                sc = closure_scenario(f, d)
                chain = ctx.chain_for_scenario(aid, sc)
                r = ctx.evaluator(chain).evaluate(anomaly)
                surface.append(
                    {
                        "architecture": aid,
                        "closure_fraction": f,
                        "closure_duration_days": d,
                        "exact": exact_payload(r, with_curves=False),
                    }
                )
    return {
        "experiment": "E2",
        "anomaly": e2.anomaly,
        "hypothetical": True,
        "scenarios": scen,
        "surface": surface,
        "seconds": time.time() - t_start,
    }
