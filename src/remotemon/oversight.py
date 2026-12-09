"""Shared parameter containers for the anomaly process and the oversight chain.

The same semantics are implemented twice: exactly, in :mod:`remotemon.markov`, and by
event simulation in :mod:`remotemon.des`. Both consume the objects defined here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Literal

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

    Periodic schedules (operator review, regulator review, submissions, semi-annual
    reports, inspections) are represented in the Markov evaluator by exponential
    timers whose mean equals half the period, which matches the mean residual time
    to the next scheduled event for a schedule with a uniformly random phase at the
    anomaly onset. The simulator can use the deterministic schedules themselves.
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
        )

    def with_(self, **changes: object) -> OversightParams:
        return replace(self, **changes)  # type: ignore[arg-type]


def periodic_rate(period_h: float) -> float:
    """Exponential rate with mean equal to half the period (zero for an infinite period)."""
    if not math.isfinite(period_h) or period_h <= 0:
        return 0.0
    return 2.0 / period_h


def delay_rate(mean_h: float) -> float:
    """Exponential rate for a delay with the given mean (zero for an infinite mean)."""
    if not math.isfinite(mean_h) or mean_h <= 0:
        return 0.0
    return 1.0 / mean_h
