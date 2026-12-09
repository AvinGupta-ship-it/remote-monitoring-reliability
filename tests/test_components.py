"""Closed-form checks: two-state availability, series and parallel systems (Section 1.D)."""

from __future__ import annotations

import math

import numpy as np
import scipy.sparse as sp
from hypothesis import given, settings
from hypothesis import strategies as st

from remotemon.components import (
    Component,
    Hazard,
    RepairTime,
    SourceNote,
    SourceRank,
    VisitLogistics,
    parallel_availability,
    series_availability,
    two_state_availability,
)
from remotemon.markov import stationary_distribution
from remotemon.units import to_hours, to_per_hour


def test_two_state_availability_matches_stationary_solution() -> None:
    lam, mu = 2e-4, 0.05
    q = sp.csr_matrix(np.array([[-lam, lam], [mu, -mu]]))
    pi = stationary_distribution(q)
    assert math.isclose(pi[0], two_state_availability(lam, mu), rel_tol=1e-12)
    assert math.isclose(pi[0], mu / (lam + mu), rel_tol=1e-12)


@given(st.lists(st.floats(0.0, 1.0), min_size=1, max_size=6))
@settings(max_examples=100)
def test_series_and_parallel_bounds(avs: list[float]) -> None:
    s = series_availability(avs)
    p = parallel_availability(avs)
    assert 0.0 <= s <= min(avs) + 1e-12
    assert max(avs) - 1e-12 <= p <= 1.0
    assert s <= p + 1e-12


def test_parallel_two_components_formula() -> None:
    a, b = 0.9, 0.8
    assert math.isclose(parallel_availability([a, b]), a + b - a * b)


def test_units_parse() -> None:
    assert to_hours("3 day") == 72.0
    assert math.isclose(to_per_hour("1 1/day"), 1.0 / 24.0)
    assert to_hours(5) == 5.0


def test_hazard_weibull_mean_matches_exponential_mean() -> None:
    h = Hazard(1e-3, weibull_shape=1.7)
    rng = np.random.default_rng(0)
    x = h.sample_ttf(rng, 200_000)
    assert abs(x.mean() - h.mttf_h) / h.mttf_h < 0.02


def test_repair_time_samples_have_requested_mean() -> None:
    rng = np.random.default_rng(1)
    for kind in ("exponential", "erlang", "lognormal", "deterministic"):
        rt = RepairTime(10.0, kind, phases=3, sigma_log=0.7)  # type: ignore[arg-type]
        x = rt.sample(rng, 100_000)
        assert abs(x.mean() - 10.0) < 0.2


def test_component_requires_one_repair_model() -> None:
    src = SourceNote("x", SourceRank.HYPOTHETICAL, "", True)
    try:
        Component("c", Hazard(1e-5), None, None, 0.0, src)
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")
    lg = VisitLogistics(1.0, 2.0, 3.0)
    c = Component("c", Hazard(1e-5), None, lg, 0.0, src)
    assert c.repair_rate(4.0, True) == 1.0 / 10.0
    assert c.repair_rate(4.0, False) == 0.0
