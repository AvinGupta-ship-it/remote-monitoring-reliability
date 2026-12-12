"""Shared parameter containers for the anomaly process and the oversight chain.

The same semantics are implemented twice: exactly, in :mod:`remotemon.markov`, and by
event simulation in :mod:`remotemon.des`. Both consume the objects defined here.

Periodic schedules (operator data review, regulator review of a portal, periodic
submission, semi-annual report, inspection) have a uniformly random phase relative to
the anomaly, so the residual time to the next scheduled event is Uniform(0, T). The
exact evaluator represents that residual by a phase-type clock: an equal-weight
mixture of Erlang(j, (k + 1) / T) distributions, j = 1..k, realized as a Coxian chain of
k phases with a single entry state (:func:`residual_mixture_cdf`). Its mean is exactly
T / 2. Where the schedule is independent of the rest of the chain (the inspection of a
persistent anomaly) the evaluator applies the uniform residual exactly instead.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Literal

import numpy as np
from scipy.stats import poisson

from remotemon.config import AnomalySpec, OversightSpec

AccessMode = Literal["realtime", "periodic", "none"]


@dataclass(frozen=True)
class AnomalyParams:
    """Anomaly type (Section 1.B.3)."""

    name: str
    label: str
    sensors: tuple[str, ...]
    persistent: bool
    duration_h: float | None = None
    instrument_observable: bool = True

    @staticmethod
    def from_spec(name: str, spec: AnomalySpec) -> AnomalyParams:
        return AnomalyParams(name, spec.label, tuple(spec.sensors), spec.persistent, spec.duration)

    def without_instruments(self) -> AnomalyParams:
        """Variant that no instrument can observe (inspection is the only path)."""
        return replace(self, instrument_observable=False)


@dataclass(frozen=True)
class OversightParams:
    """Timers of the operator and regulator awareness process (hours).

    ``schedule_phases`` is the number of phases k of the clocks that represent the
    operator review, regulator review, submission and semi-annual schedules;
    ``inspection_phases`` is the number of phases of the inspection clock used for
    transient anomalies (for persistent anomalies the inspection residual is exact).
    """

    buffer_h: float
    buffer_phases: int
    alarm_ack_h: float
    alarm_phases: int
    p_missed_alarm: float
    operator_review_h: float
    report_compliance: float
    report_delay_h: float
    report_phases: int
    semiannual_h: float
    access_mode: AccessMode
    regulator_review_h: float
    submission_period_h: float
    submission_review_h: float
    inspection_h: float
    duration_phases: int
    schedule_phases: int = 64
    inspection_phases: int = 8

    @staticmethod
    def from_spec(spec: OversightSpec, buffer_h: float) -> OversightParams:
        return OversightParams(
            buffer_h=buffer_h,
            buffer_phases=spec.buffer_phases,
            alarm_ack_h=spec.alarm_ack_mean,
            alarm_phases=spec.alarm_phases,
            p_missed_alarm=spec.p_missed_alarm,
            operator_review_h=spec.operator_review_period,
            report_compliance=spec.report_compliance,
            report_delay_h=spec.report_delay_mean,
            report_phases=spec.report_phases,
            semiannual_h=spec.semiannual_period,
            access_mode=spec.access_mode,
            regulator_review_h=spec.regulator_review_period,
            submission_period_h=spec.submission_period,
            submission_review_h=spec.submission_review_delay,
            inspection_h=spec.inspection_period,
            duration_phases=spec.duration_phases,
            schedule_phases=spec.schedule_phases,
            inspection_phases=spec.inspection_phases,
        )

    def with_(self, **changes: object) -> OversightParams:
        return replace(self, **changes)  # type: ignore[arg-type]


def clock_rate(period_h: float, phases: int) -> float:
    """Phase rate (k + 1) / T of the residual clock; zero for an infinite or zero period."""
    if not math.isfinite(period_h) or period_h <= 0 or phases < 1:
        return 0.0
    return (phases + 1) / period_h


@dataclass(frozen=True)
class Clock:
    """Coxian phase-type clock whose time to fire is a mixture of Erlang(j, rate), j = 1..k.

    From phase j (1-based) the clock advances to phase j + 1 at rate ``rate (k - j) / (k - j + 1)``
    and fires at rate ``rate / (k - j + 1)``; started in phase 1 this gives each j the
    probability 1 / k, so the time to fire is the equal-weight mixture whose mean is k / 2 / rate
    = T / 2 when ``rate = (k + 1) / T``.
    """

    phases: int
    rate: float

    @staticmethod
    def for_period(period_h: float, phases: int) -> Clock:
        r = clock_rate(period_h, phases)
        return Clock(phases if r > 0 else 0, r)

    @property
    def active(self) -> bool:
        return self.rate > 0 and self.phases > 0

    def steps(self, phase: int) -> tuple[float, float]:
        """(advance rate, fire rate) from ``phase``."""
        if not self.active:
            return 0.0, 0.0
        remaining = self.phases - phase + 1
        fire = self.rate / remaining
        return self.rate - fire, fire

    def sample(self, rng: np.random.Generator) -> float:
        """Draw a time to fire (inf for an inactive clock)."""
        if not self.active:
            return math.inf
        j = int(rng.integers(1, self.phases + 1))
        return float(rng.gamma(j, 1.0 / self.rate))


def residual_mixture_cdf(t: np.ndarray | float, period_h: float, phases: int) -> np.ndarray:
    """CDF of the phase-type residual: E[min(N(t), k)] / k with N(t) ~ Poisson((k + 1) t / T)."""
    tt = np.atleast_1d(np.asarray(t, dtype=float))
    k = phases
    mu = clock_rate(period_h, k)
    if mu <= 0:
        return np.zeros_like(tt)
    lam = mu * tt
    # E[min(N, k)] = sum_{j=1}^{k} P(N >= j)
    js = np.arange(1, k + 1)
    tail = 1.0 - poisson.cdf(js[:, None] - 1, lam[None, :])
    return np.asarray(tail.sum(axis=0) / k)


def uniform_residual_cdf(t: np.ndarray | float, period_h: float) -> np.ndarray:
    """CDF of the uniform residual min(t / T, 1) of a schedule with random phase."""
    tt = np.atleast_1d(np.asarray(t, dtype=float))
    if not math.isfinite(period_h) or period_h <= 0:
        return np.zeros_like(tt)
    return np.clip(tt / period_h, 0.0, 1.0)


def residual_mixture_max_error(phases: int, n: int = 4001) -> float:
    """Largest absolute difference between the phase-type residual CDF and the uniform CDF."""
    t = np.linspace(0.0, 2.0, n)
    return float(np.abs(residual_mixture_cdf(t, 1.0, phases) - uniform_residual_cdf(t, 1.0)).max())
