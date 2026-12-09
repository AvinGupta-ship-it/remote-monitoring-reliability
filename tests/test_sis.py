"""IEC low-demand PFD formulas agree with a long-horizon simulation (Section 1.B.6)."""

from __future__ import annotations

import numpy as np

from remotemon.sis import pfd_1oo1, pfd_1oo2, simulate_pfd


def test_pfd_formulas_match_simulation() -> None:
    lam, t_pt, beta = 2e-6, 8760.0, 0.1
    rng = np.random.default_rng(11)
    s1 = simulate_pfd(lam, t_pt, beta, 1, 20000.0, 1.0 / 240.0, rng)
    f1 = pfd_1oo1(lam, t_pt)
    assert abs(s1.pfd - f1) < 4 * s1.se + 0.02 * f1
    s2 = simulate_pfd(lam, t_pt, beta, 2, 40000.0, 1.0 / 240.0, rng)
    f2 = pfd_1oo2(lam, t_pt, beta)
    assert abs(s2.pfd - f2) < 4 * s2.se + 0.05 * f2


def test_pfd_monotone_in_interval_and_redundancy_helps() -> None:
    lam = 1e-6
    prev = 0.0
    for months in (1, 3, 6, 12, 24):
        p = pfd_1oo1(lam, months * 730.0)
        assert p > prev
        prev = p
        assert pfd_1oo2(lam, months * 730.0, 0.05) < p
