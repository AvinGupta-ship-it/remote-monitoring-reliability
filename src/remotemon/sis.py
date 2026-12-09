"""Automatic shut-off (safety instrumented function) reliability (Section 1.B.6).

Average probability of failure on demand for low-demand operation from the IEC
61508 / IEC 61511 simplified relations as given in open literature (Rausand 2014,
doi:10.1002/9781118776353), with a beta-factor common-cause term for 1oo2, plus a
per-demand failure probability for components with demand-based data. The formulas
are checked against a direct simulation of hidden failures, proof tests and random
demands.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


def pfd_1oo1(lambda_du: float, t_pt: float, p_demand: float = 0.0) -> float:
    """PFD_avg of a single channel: lambda_DU * T / 2 (+ per-demand probability)."""
    return lambda_du * t_pt / 2.0 + p_demand


def pfd_1oo2(lambda_du: float, t_pt: float, beta: float, p_demand: float = 0.0) -> float:
    """PFD_avg of a 1-out-of-2 channel with beta-factor common cause.

    ((1 - beta) lambda_DU T)^2 / 3 + beta lambda_DU T / 2, plus the per-demand term
    treated as independent between channels (p^2) with a beta share (beta p).
    """
    ind = (1.0 - beta) * lambda_du
    return (ind * t_pt) ** 2 / 3.0 + beta * lambda_du * t_pt / 2.0 + (1.0 - beta) * p_demand**2 + beta * p_demand


@dataclass
class PFDSimulation:
    """Result of the simulation check."""

    pfd: float
    se: float
    demands: int
    failures: int


def simulate_pfd(
    lambda_du: float,
    t_pt: float,
    beta: float,
    channels: int,
    years: float,
    demand_rate_per_h: float,
    rng: np.random.Generator,
    p_demand: float = 0.0,
) -> PFDSimulation:
    """Estimate PFD_avg by simulating hidden failures restored at proof tests.

    Dangerous undetected failures of each channel occur at rate (1 - beta) lambda_DU;
    common-cause failures at rate beta lambda_DU fail every channel. Demands arrive as a
    Poisson process and fail if every channel is failed (or, independently, with the
    per-demand probability).
    """
    horizon = years * 8760.0
    n_tests = int(math.ceil(horizon / t_pt))
    failures = 0
    demands = 0
    ind_rate = (1.0 - beta) * lambda_du if channels > 1 else lambda_du
    ccf_rate = beta * lambda_du if channels > 1 else 0.0
    for k in range(n_tests):
        t0 = k * t_pt
        t1 = min((k + 1) * t_pt, horizon)
        # failure times within the interval (channels are as-good-as-new after a proof test)
        ch_fail = t0 + rng.exponential(1.0 / ind_rate, channels) if ind_rate > 0 else np.full(channels, math.inf)
        ccf = t0 + rng.exponential(1.0 / ccf_rate) if ccf_rate > 0 else math.inf
        all_failed_at = float(min(max(ch_fail), ccf))
        n_dem = rng.poisson(demand_rate_per_h * (t1 - t0))
        if n_dem == 0:
            continue
        dts = rng.uniform(t0, t1, n_dem)
        demands += n_dem
        hidden = int((dts >= all_failed_at).sum())
        failures += hidden
        if p_demand > 0:
            # per-demand failures of channels not already failed
            ok = dts < all_failed_at
            if channels == 1:
                failures += int(rng.binomial(int(ok.sum()), p_demand))
            else:
                p_both = (1.0 - beta) * p_demand**2 + beta * p_demand
                failures += int(rng.binomial(int(ok.sum()), p_both))
    pfd = failures / demands if demands else math.nan
    se = math.sqrt(pfd * (1.0 - pfd) / demands) if demands else math.nan
    return PFDSimulation(pfd, se, demands, failures)
