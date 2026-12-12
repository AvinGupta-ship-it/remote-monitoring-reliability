"""Latency and awareness metrics (Section 1.B.7) and Monte Carlo error checks."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

from remotemon.des import SimulationResult
from remotemon.markov import AwarenessResult

HORIZONS_OP_H: dict[str, float] = {"1h": 1.0, "24h": 24.0, "7d": 168.0, "30d": 720.0}
HORIZONS_REG_H: dict[str, float] = {"24h": 24.0, "7d": 168.0, "30d": 720.0, "6mo": 4380.0}


@dataclass
class HeadlineMetrics:
    """Summary metrics for one architecture, anomaly type and scenario."""

    p_op_1h: float
    p_op_24h: float
    p_op_7d: float
    p_op_30d: float
    p_reg_24h: float
    p_reg_7d: float
    p_reg_30d: float
    p_reg_6mo: float
    mean_op_h: float
    q95_op_h: float
    mean_reg_h: float
    q90_reg_h: float
    q95_reg_h: float
    q99_reg_h: float
    unobserved_fraction: float
    p_missed_24h_operator: float
    p_missed_detection: float
    p_auto_action: float
    mean_auto_h: float

    def as_dict(self) -> dict[str, float]:
        return asdict(self)


def headline_from_exact(r: AwarenessResult, pfd: float = 0.0) -> HeadlineMetrics:
    """Headline metrics from an exact (Markov) result; auto action scaled by (1 - PFD)."""
    return HeadlineMetrics(
        p_op_1h=r.cdf_at("op", 1.0),
        p_op_24h=r.cdf_at("op", 24.0),
        p_op_7d=r.cdf_at("op", 168.0),
        p_op_30d=r.cdf_at("op", 720.0),
        p_reg_24h=r.cdf_at("reg", 24.0),
        p_reg_7d=r.cdf_at("reg", 168.0),
        p_reg_30d=r.cdf_at("reg", 720.0),
        p_reg_6mo=r.cdf_at("reg", 4380.0),
        mean_op_h=r.mean_op_h,
        q95_op_h=r.quantile("op", 0.95),
        mean_reg_h=r.mean_reg_h,
        q90_reg_h=r.quantile("reg", 0.90),
        q95_reg_h=r.quantile("reg", 0.95),
        q99_reg_h=r.quantile("reg", 0.99),
        unobserved_fraction=r.unobserved_fraction,
        p_missed_24h_operator=1.0 - r.cdf_at("op", 24.0),
        p_missed_detection=r.p_missed,
        p_auto_action=r.cdf_at("auto", 0.0) * (1.0 - pfd),
        mean_auto_h=r.mean_auto_h,
    )


def headline_from_simulation(s: SimulationResult) -> HeadlineMetrics:
    """Headline metrics from a simulation result."""
    return HeadlineMetrics(
        p_op_1h=s.cdf_at("op", 1.0),
        p_op_24h=s.cdf_at("op", 24.0),
        p_op_7d=s.cdf_at("op", 168.0),
        p_op_30d=s.cdf_at("op", 720.0),
        p_reg_24h=s.cdf_at("reg", 24.0),
        p_reg_7d=s.cdf_at("reg", 168.0),
        p_reg_30d=s.cdf_at("reg", 720.0),
        p_reg_6mo=s.cdf_at("reg", 4380.0),
        mean_op_h=s.mean_op_h,
        q95_op_h=s.q95_op_h,
        mean_reg_h=s.mean_reg_h,
        q90_reg_h=s.q90_reg_h,
        q95_reg_h=s.q95_reg_h,
        q99_reg_h=s.q99_reg_h,
        unobserved_fraction=s.unobserved_fraction,
        p_missed_24h_operator=1.0 - s.cdf_at("op", 24.0),
        p_missed_detection=s.p_missed,
        p_auto_action=s.cdf_at("auto", 0.0),
        mean_auto_h=math.nan,
    )


def relative_standard_error(value: float, se: float) -> float:
    """Standard error relative to the value (inf when the value is zero)."""
    if value == 0 or not math.isfinite(value):
        return math.inf
    return abs(se / value)


def meets_two_percent_rule(value: float, se: float, absolute_tolerance: float | None = None) -> bool:
    """Section 2.2 rule: SE below 2 % of the value, or below a stated absolute tolerance."""
    if absolute_tolerance is not None and se <= absolute_tolerance:
        return True
    return relative_standard_error(value, se) < 0.02
