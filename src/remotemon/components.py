"""Component definitions: hazards, repair-time distributions and source metadata.

Every component alternates between an up state and a down state. Failures follow an
exponential (or Weibull, simulator only) hazard; repairs follow one of the
distributions in :class:`RepairTime`. Components whose repair needs a site visit
carry a logistics model (:class:`VisitLogistics`) whose access term depends on the
access state of the environment (Section 1.B.2 of the project manual).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Literal

import numpy as np

RepairKind = Literal["exponential", "erlang", "lognormal", "deterministic"]


class SourceRank(int, Enum):
    """Source hierarchy of Section 2.3 of the project manual."""

    REGULATION = 1
    AGENCY_DATASET = 2
    PEER_REVIEWED = 3
    LABORATORY_REPORT = 4
    GREY = 5
    HYPOTHETICAL = 9


@dataclass(frozen=True)
class SourceNote:
    """Provenance of a parameter value."""

    source_id: str
    rank: SourceRank
    citation: str
    hypothetical: bool = False
    range_low: float | None = None
    range_high: float | None = None


@dataclass(frozen=True)
class RepairTime:
    """Repair (restoration) time distribution.

    ``mean_h`` is the mean in hours. ``phases`` is the number of Erlang phases
    used by the exact Markov evaluator (``1`` gives an exponential repair).
    ``sigma_log`` is the log-standard deviation of the lognormal used by the
    simulator when ``kind == "lognormal"``.
    """

    mean_h: float
    kind: RepairKind = "exponential"
    phases: int = 1
    sigma_log: float = 0.5

    def __post_init__(self) -> None:
        if self.mean_h < 0 or not math.isfinite(self.mean_h):
            raise ValueError("repair mean must be finite and non-negative")
        if self.phases < 1:
            raise ValueError("phases must be >= 1")

    def sample(self, rng: np.random.Generator, size: int | None = None) -> np.ndarray:
        """Draw repair times."""
        n = 1 if size is None else size
        if self.mean_h == 0:
            out = np.zeros(n)
        elif self.kind == "exponential":
            out = rng.exponential(self.mean_h, n)
        elif self.kind == "erlang":
            out = rng.gamma(self.phases, self.mean_h / self.phases, n)
        elif self.kind == "lognormal":
            mu = math.log(self.mean_h) - 0.5 * self.sigma_log**2
            out = rng.lognormal(mu, self.sigma_log, n)
        else:
            out = np.full(n, self.mean_h)
        return out


@dataclass(frozen=True)
class VisitLogistics:
    """Site-visit repair time, T_rep = T_detect + T_mobilize + T_access(s) + T_fix.

    All terms in hours. ``T_access`` is supplied by the environment (access state).
    """

    detect_h: float
    mobilize_h: float
    fix_h: float
    fix_phases: int = 1
    fix_kind: RepairKind = "exponential"
    fix_sigma_log: float = 0.5

    def mean_h(self, access_h: float) -> float:
        """Mean repair time for a given access time."""
        return self.detect_h + self.mobilize_h + access_h + self.fix_h

    def rate(self, access_h: float, accessible: bool) -> float:
        """Repair completion rate per hour (zero while the site is inaccessible)."""
        if not accessible:
            return 0.0
        return 1.0 / self.mean_h(access_h)


@dataclass(frozen=True)
class Hazard:
    """Failure hazard: exponential, or Weibull (simulator only)."""

    rate_per_h: float
    weibull_shape: float = 1.0

    def __post_init__(self) -> None:
        if self.rate_per_h < 0:
            raise ValueError("failure rate must be non-negative")
        if self.weibull_shape <= 0:
            raise ValueError("Weibull shape must be positive")

    @property
    def mttf_h(self) -> float:
        """Mean time to failure in hours."""
        return math.inf if self.rate_per_h == 0 else 1.0 / self.rate_per_h

    def sample_ttf(self, rng: np.random.Generator, size: int | None = None) -> np.ndarray:
        """Draw times to failure (Weibull with the same mean when shape != 1)."""
        n = 1 if size is None else size
        if self.rate_per_h == 0:
            return np.full(n, np.inf)
        if self.weibull_shape == 1.0:
            return rng.exponential(self.mttf_h, n)
        scale = self.mttf_h / math.gamma(1.0 + 1.0 / self.weibull_shape)
        return scale * rng.weibull(self.weibull_shape, n)


@dataclass(frozen=True)
class Component:
    """A monitored-chain component with its hazard, repair model and provenance."""

    name: str
    hazard: Hazard
    repair: RepairTime | None = None
    logistics: VisitLogistics | None = None
    ccf_beta: float = 0.0
    source: SourceNote = field(default_factory=lambda: SourceNote("unspecified", SourceRank.HYPOTHETICAL, "", True))

    def __post_init__(self) -> None:
        if (self.repair is None) == (self.logistics is None):
            raise ValueError("exactly one of repair or logistics must be given")
        if not 0.0 <= self.ccf_beta < 1.0:
            raise ValueError("ccf_beta must be in [0, 1)")

    @property
    def needs_visit(self) -> bool:
        """Whether restoration requires a site visit."""
        return self.logistics is not None

    def repair_rate(self, access_h: float, accessible: bool) -> float:
        """Exponential-equivalent repair rate given the access state."""
        if self.logistics is not None:
            return self.logistics.rate(access_h, accessible)
        assert self.repair is not None
        return 0.0 if self.repair.mean_h == 0 else 1.0 / self.repair.mean_h

    def repair_phases(self) -> int:
        """Erlang phases of the repair distribution used by the Markov evaluator."""
        if self.logistics is not None:
            return self.logistics.fix_phases
        assert self.repair is not None
        return self.repair.phases


def two_state_availability(failure_rate: float, repair_rate: float) -> float:
    """Steady-state availability mu / (lambda + mu) of a two-state component."""
    if failure_rate == 0:
        return 1.0
    if repair_rate == 0:
        return 0.0
    return repair_rate / (failure_rate + repair_rate)


def series_availability(availabilities: list[float]) -> float:
    """Availability of a series system of independent components."""
    out = 1.0
    for a in availabilities:
        out *= a
    return out


def parallel_availability(availabilities: list[float]) -> float:
    """Availability of a parallel (1-out-of-n) system of independent components."""
    out = 1.0
    for a in availabilities:
        out *= 1.0 - a
    return 1.0 - out
