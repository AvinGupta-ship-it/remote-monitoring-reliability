"""Simulator agrees with the exact chain on a Markovian configuration (Section 1.D)."""

from __future__ import annotations

import numpy as np

from remotemon.architecture import build_chain
from remotemon.des import simulate_awareness
from remotemon.markov import MarkovEvaluator
from remotemon.oversight import AnomalyParams, OversightParams


def test_des_matches_ctmc_within_monte_carlo_error(cfg) -> None:  # type: ignore[no-untyped-def]
    chain = build_chain(
        "A3",
        cfg.architectures["A3"],
        cfg.components,
        cfg.access_scenarios["scenario_hypothetical_seasonal"],
    )
    ov = OversightParams.from_spec(cfg.oversight, chain.buffer_h)
    ev = MarkovEvaluator(chain, ov, t_max=2160.0, grid_points=40)
    a = AnomalyParams.from_spec("annulus_pressure", cfg.anomalies["annulus_pressure"])
    r = ev.evaluate(a)
    s = simulate_awareness(
        chain,
        ov,
        a,
        ev.t_grid,
        np.random.SeedSequence(7),
        24,
        40 * 8760.0,
        4 * 8760.0,
        300,
        "exponential",
        "markov",
    )
    for t in (1.0, 24.0, 168.0, 720.0):
        for which in ("op", "reg"):
            diff = abs(r.cdf_at(which, t) - s.cdf_at(which, t))
            se = max(s.se_at(which, t), 1e-3)
            assert diff < 4.0 * se + 0.005, (which, t, diff, se)
