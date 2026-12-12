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
    vals, _, _, _ = transient_functionals(sp.csr_matrix(q), p0, t, f)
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
    vals, _, _, _ = transient_functionals(sp.csr_matrix(q), p0, t, f)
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


def test_residual_clock_matches_mixture_and_uniform_bounds() -> None:
    """The Coxian clock reproduces the Erlang mixture; its mean is T/2 and its CDF error vs uniform is bounded."""
    from remotemon.oversight import Clock, residual_mixture_cdf, residual_mixture_max_error

    period, k = 240.0, 16
    clock = Clock.for_period(period, k)
    n = k + 1
    q = np.zeros((n, n))
    for j in range(1, k + 1):
        adv, fire = clock.steps(j)
        q[j - 1, j - 1] = -(adv + fire)
        if adv > 0:
            q[j - 1, j] += adv
        q[j - 1, k] += fire
    p0 = np.zeros(n)
    p0[0] = 1.0
    t = np.array([10.0, 60.0, 120.0, 200.0, 240.0, 300.0])
    f = np.zeros((1, n))
    f[0, k] = 1.0
    vals, _, _, _ = transient_functionals(sp.csr_matrix(q), p0, t, f)
    assert np.allclose(vals[0], residual_mixture_cdf(t, period, k), atol=1e-8)
    g, h, p_abs, mean = absorption_quantities(sp.csr_matrix(q[:k, :k]), q[:k, k], p0[:k])
    assert math.isclose(p_abs, 1.0, abs_tol=1e-12)
    assert math.isclose(mean, period / 2.0, rel_tol=1e-10)
    assert residual_mixture_max_error(16) < 0.08
    assert residual_mixture_max_error(64) < 0.045
    assert residual_mixture_max_error(64) < residual_mixture_max_error(16)


def test_inspection_only_matches_closed_form(cfg) -> None:  # type: ignore[no-untyped-def]
    """A persistent anomaly that no instrument records: P(within t) = min(t/T, 1), mean T/2, q95 = 0.95 T."""
    chain = build_chain(
        "A1",
        cfg.architectures["A1"],
        cfg.components,
        cfg.access_scenarios["scenario_hypothetical_seasonal"],
    )
    period = 30 * 24.0
    ov = OversightParams.from_spec(cfg.oversight, chain.buffer_h).with_(inspection_h=period)
    ev = MarkovEvaluator(chain, ov, t_max=8760.0, grid_points=80)
    a = AnomalyParams.from_spec("annulus_pressure", cfg.anomalies["annulus_pressure"]).without_instruments()
    r = ev.evaluate(a)
    for t in (24.0, 168.0, 360.0, 720.0, 4380.0):
        assert math.isclose(r.cdf_at("reg", t), min(t / period, 1.0), abs_tol=1e-9)
    assert math.isclose(r.mean_reg_h, period / 2.0, rel_tol=1e-12)
    assert math.isclose(r.quantile("reg", 0.95), 0.95 * period, rel_tol=1e-6)


def test_truncated_mean_matches_quadrature(cfg) -> None:  # type: ignore[no-untyped-def]
    """E[min(X, U)] from the LU formula equals the integral of the product of survival functions."""
    chain = build_chain(
        "A1",
        cfg.architectures["A1"],
        cfg.components,
        cfg.access_scenarios["scenario_hypothetical_road"],
    )
    period = 90 * 24.0
    ov = OversightParams.from_spec(cfg.oversight, chain.buffer_h).with_(inspection_h=period, schedule_phases=8)
    ev = MarkovEvaluator(chain, ov, t_max=period, grid_points=1500, t_min=0.01)
    a = AnomalyParams.from_spec("annulus_pressure", cfg.anomalies["annulus_pressure"])
    r = ev.evaluate(a)
    # the survival functions already include the uniform inspection factor
    quad_op = float(np.trapezoid(1.0 - r.f_op, r.t_grid))
    quad_reg = float(np.trapezoid(1.0 - r.f_reg, r.t_grid))
    assert abs(quad_op - r.mean_op_h) / r.mean_op_h < 0.01
    assert abs(quad_reg - r.mean_reg_h) / r.mean_reg_h < 0.01
    assert r.cdf_at("reg", period) > 0.999999
