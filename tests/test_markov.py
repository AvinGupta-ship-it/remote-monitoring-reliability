"""Exact-evaluator checks: phase-type distributions, uniformization, availability lumping."""

from __future__ import annotations

import math

import numpy as np
import scipy.sparse as sp
from scipy.linalg import expm

from remotemon.architecture import build_chain
from remotemon.components import two_state_availability
from remotemon.markov import (
    MarkovEvaluator,
    absorption_quantities,
    build_base_chain,
    transient_functionals,
)
from remotemon.oversight import AnomalyParams, OversightParams


def test_uniformization_matches_matrix_exponential() -> None:
    rng = np.random.default_rng(3)
    n = 12
    a = rng.uniform(0, 1, (n, n))
    np.fill_diagonal(a, 0)
    q = a - np.diag(a.sum(axis=1))
    p0 = rng.dirichlet(np.ones(n))
    t = np.array([0.0, 0.3, 1.0, 4.0])
    f = np.eye(n)
    vals, _, _ = transient_functionals(sp.csr_matrix(q), p0, t, f)
    for j, tj in enumerate(t):
        exact = p0 @ expm(q * tj)
        assert np.allclose(vals[:, j], exact, atol=1e-9)


def test_erlang_phase_type_first_passage() -> None:
    """F(t) = 1 - alpha exp(T t) 1 for an Erlang-3 chain equals the Gamma CDF."""
    from scipy.stats import gamma

    k, rate = 3, 0.5
    n = k + 1
    q = np.zeros((n, n))
    for i in range(k):
        q[i, i] = -rate
        q[i, i + 1] = rate
    p0 = np.zeros(n)
    p0[0] = 1.0
    t = np.array([0.5, 2.0, 5.0, 10.0, 20.0])
    f = np.zeros((1, n))
    f[0, k] = 1.0
    vals, _, _ = transient_functionals(sp.csr_matrix(q), p0, t, f)
    assert np.allclose(vals[0], gamma.cdf(t, k, scale=1 / rate), atol=1e-9)
    g, h, p_abs, mean = absorption_quantities(sp.csr_matrix(q[:k, :k]), q[:k, k], p0[:k])
    assert math.isclose(p_abs, 1.0, abs_tol=1e-12)
    assert math.isclose(mean, k / rate, rel_tol=1e-10)


def test_base_chain_marginals_match_two_state_formula(cfg) -> None:  # type: ignore[no-untyped-def]
    chain = build_chain(
        "A1",
        cfg.architectures["A1"],
        cfg.components,
        cfg.access_scenarios["scenario_hypothetical_road"],
    )
    base = build_base_chain(chain)
    env = chain.environment
    for name in ("logger", "power", "spt"):
        blk = chain.blocks[name]
        lam = blk.failure_rate  # type: ignore[union-attr]
        mu = blk.component.repair_rate(env.access_h[0], env.accessible[0])  # type: ignore[union-attr]
        expected = two_state_availability(lam, mu)
        got = float(base.pi @ base.block_up[name])
        assert math.isclose(got, expected, rel_tol=1e-9), name


def test_stationary_distribution_sums_to_one_and_is_invariant(cfg) -> None:  # type: ignore[no-untyped-def]
    chain = build_chain(
        "A7",
        cfg.architectures["A7"],
        cfg.components,
        cfg.access_scenarios["scenario_hypothetical_seasonal"],
    )
    base = build_base_chain(chain)
    assert math.isclose(base.pi.sum(), 1.0, abs_tol=1e-12)
    assert np.abs(base.pi @ base.q).max() < 1e-10


def test_cdfs_monotone_and_bounded(cfg) -> None:  # type: ignore[no-untyped-def]
    chain = build_chain(
        "A2",
        cfg.architectures["A2"],
        cfg.components,
        cfg.access_scenarios["scenario_hypothetical_seasonal"],
    )
    ov = OversightParams.from_spec(cfg.oversight, chain.buffer_h)
    ev = MarkovEvaluator(chain, ov, t_max=4380.0, grid_points=60)
    r = ev.evaluate(AnomalyParams.from_spec("transient_pressure_24h", cfg.anomalies["transient_pressure_24h"]))
    for f in (r.f_op, r.f_reg, r.f_auto):
        assert np.all(np.diff(f) >= -1e-9)
        assert f.min() >= -1e-12 and f.max() <= 1.0 + 1e-9
    assert r.f_reg[-1] <= r.f_op[-1] + 1e-9
    assert 0.0 <= r.p_missed <= 1.0
    assert r.f_op[-1] <= 1.0 - r.p_missed + 1e-9
    assert r.f_op[-1] > 0.9
