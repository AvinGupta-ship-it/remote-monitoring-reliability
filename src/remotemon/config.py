"""Configuration schema (Section 2.1.4 of the project manual).

Every experiment is described by YAML files under ``configs/`` validated by the
pydantic models in this module. Durations and rates may carry units; they are
converted to hours and per-hour at parsing time.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from remotemon.units import to_dimensionless, to_hours, to_per_hour


class StrictModel(BaseModel):
    """Base model that rejects unknown fields."""

    model_config = ConfigDict(extra="forbid")


class SourceSpec(StrictModel):
    """Provenance of a parameter (Section 2.3)."""

    source_id: str
    rank: int = Field(ge=1, le=9)
    citation: str = ""
    hypothetical: bool = False
    range_low: float | None = None
    range_high: float | None = None


class RepairSpec(StrictModel):
    """Repair without a site visit (self-restoring or remotely restored)."""

    mean: float
    kind: Literal["exponential", "erlang", "lognormal", "deterministic"] = "exponential"
    phases: int = Field(default=1, ge=1)
    sigma_log: float = Field(default=0.5, gt=0)

    @field_validator("mean", mode="before")
    @classmethod
    def _mean(cls, v: Any) -> float:
        return to_hours(v)


class LogisticsSpec(StrictModel):
    """Site-visit repair: detect + mobilize + access(s) + fix (all hours)."""

    detect: float
    mobilize: float
    fix: float
    fix_phases: int = Field(default=1, ge=1)
    fix_kind: Literal["exponential", "erlang", "lognormal", "deterministic"] = "exponential"
    fix_sigma_log: float = Field(default=0.5, gt=0)

    @field_validator("detect", "mobilize", "fix", mode="before")
    @classmethod
    def _hours(cls, v: Any) -> float:
        return to_hours(v)


class ComponentSpec(StrictModel):
    """A component entry of ``configs/components.yaml``."""

    description: str = ""
    failure_rate: float
    weibull_shape: float = Field(default=1.0, gt=0)
    ccf_beta: float = Field(default=0.0, ge=0, lt=1)
    repair: RepairSpec | None = None
    logistics: LogisticsSpec | None = None
    source: SourceSpec

    @field_validator("failure_rate", mode="before")
    @classmethod
    def _rate(cls, v: Any) -> float:
        return to_per_hour(v)

    @model_validator(mode="after")
    def _one_repair(self) -> ComponentSpec:
        if (self.repair is None) == (self.logistics is None):
            raise ValueError("exactly one of 'repair' or 'logistics' is required")
        return self


class TelemetrySpec(StrictModel):
    """Telemetry path: equipment failures (site visit) and carrier outages (self-restoring)."""

    description: str = ""
    equipment_failure_rate: float
    equipment_ccf_beta: float = Field(default=0.0, ge=0, lt=1)
    logistics: LogisticsSpec
    outage_rate: float
    outage_mean: float
    outage_kind: Literal["exponential", "erlang", "lognormal", "deterministic"] = "exponential"
    outage_sigma_log: float = Field(default=0.5, gt=0)
    source: SourceSpec

    @field_validator("equipment_failure_rate", "outage_rate", mode="before")
    @classmethod
    def _rate(cls, v: Any) -> float:
        return to_per_hour(v)

    @field_validator("outage_mean", mode="before")
    @classmethod
    def _hours(cls, v: Any) -> float:
        return to_hours(v)


class ComponentsConfig(StrictModel):
    """All component definitions."""

    downhole_gauge: ComponentSpec
    surface_transmitter: ComponentSpec
    data_logger: ComponentSpec
    grid_power: ComponentSpec
    hybrid_power_unit: ComponentSpec
    telemetry: TelemetrySpec


class ArchitectureSpec(StrictModel):
    """One entry of the architecture catalog A1-A8."""

    label: str
    description: str = ""
    dpg_units: int = Field(ge=1, le=2)
    spt_units: int = Field(ge=1, le=2)
    telemetry_paths: int = Field(ge=1, le=2)
    buffer_hours: float = Field(ge=0)
    power: Literal["grid", "hybrid"]

    @field_validator("buffer_hours", mode="before")
    @classmethod
    def _hours(cls, v: Any) -> float:
        if isinstance(v, str) and v.strip().lower() in {"inf", "unlimited"}:
            return float("inf")
        return to_hours(v)


class AccessStateSpec(StrictModel):
    """One access state of the Markov-modulated logistics process."""

    name: str
    mean_sojourn: float
    access_time: float
    accessible: bool = True

    @field_validator("mean_sojourn", "access_time", mode="before")
    @classmethod
    def _hours(cls, v: Any) -> float:
        if isinstance(v, str) and v.strip().lower() in {"inf", "permanent"}:
            return float("inf")
        return to_hours(v)


class AccessScenarioSpec(StrictModel):
    """Access scenario: states visited cyclically (state i -> state i+1 -> ... -> state 0)."""

    label: str
    hypothetical: bool = True
    source: SourceSpec | None = None
    states: list[AccessStateSpec] = Field(min_length=1)

    @field_validator("hypothetical")
    @classmethod
    def _labeled(cls, v: bool) -> bool:
        return v


class OversightSpec(StrictModel):
    """Operator alarm handling, reporting and regulator data access / inspection."""

    alarm_ack_mean: float
    alarm_phases: int = Field(default=2, ge=1)
    p_missed_alarm: float = Field(ge=0, le=1)
    operator_review_period: float
    report_compliance: float = Field(ge=0, le=1)
    report_delay_mean: float
    report_phases: int = Field(default=2, ge=1)
    semiannual_period: float
    access_mode: Literal["realtime", "periodic", "none"]
    regulator_review_period: float
    submission_period: float
    submission_review_delay: float
    inspection_period: float
    buffer_phases: int = Field(default=3, ge=1)
    duration_phases: int = Field(default=2, ge=1)
    schedule_phases: int = Field(default=64, ge=1)
    inspection_phases: int = Field(default=8, ge=1)
    source: SourceSpec

    @field_validator(
        "alarm_ack_mean",
        "operator_review_period",
        "report_delay_mean",
        "semiannual_period",
        "regulator_review_period",
        "submission_period",
        "submission_review_delay",
        "inspection_period",
        mode="before",
    )
    @classmethod
    def _hours(cls, v: Any) -> float:
        if isinstance(v, str) and v.strip().lower() in {"inf", "never"}:
            return float("inf")
        return to_hours(v)

    @field_validator("p_missed_alarm", "report_compliance", mode="before")
    @classmethod
    def _prob(cls, v: Any) -> float:
        return to_dimensionless(v)

    @model_validator(mode="after")
    def _positive_delays(self) -> OversightSpec:
        if self.alarm_ack_mean <= 0 or self.report_delay_mean <= 0:
            raise ValueError("alarm_ack_mean and report_delay_mean must be positive")
        return self


class AnomalySpec(StrictModel):
    """Anomaly type: which sensors can observe it and whether it persists."""

    label: str
    sensors: list[Literal["spt", "dpg"]] = Field(min_length=1)
    persistent: bool
    duration: float | None = None

    @field_validator("duration", mode="before")
    @classmethod
    def _hours(cls, v: Any) -> float | None:
        return None if v is None else to_hours(v)

    @model_validator(mode="after")
    def _duration(self) -> AnomalySpec:
        if not self.persistent and self.duration is None:
            raise ValueError("transient anomalies need a duration")
        return self


class SISSpec(StrictModel):
    """Automatic shut-off (SIS) parameters for the IEC low-demand formulas."""

    lambda_du: float
    p_demand: float = Field(default=0.0, ge=0, le=1)
    proof_test_interval: float
    ccf_beta: float = Field(ge=0, lt=1)
    source: SourceSpec

    @field_validator("lambda_du", mode="before")
    @classmethod
    def _rate(cls, v: Any) -> float:
        return to_per_hour(v)

    @field_validator("proof_test_interval", mode="before")
    @classmethod
    def _hours(cls, v: Any) -> float:
        return to_hours(v)


class NumericsSpec(StrictModel):
    """Numerical settings of the exact evaluator."""

    t_max: float = 17520.0
    grid_points: int = Field(default=240, ge=10)
    t_min: float = 0.05
    uniformization_tol: float = Field(default=1e-10, gt=0)

    @field_validator("t_max", "t_min", mode="before")
    @classmethod
    def _hours(cls, v: Any) -> float:
        return to_hours(v)


class DESSpec(StrictModel):
    """Discrete-event simulation sizes."""

    trajectories: int = Field(ge=2)
    horizon: float
    warmup: float
    anomalies_per_trajectory: int = Field(ge=1)
    timers: Literal["phase_type", "deterministic"] = "deterministic"
    repairs: Literal["markov", "general"] = "general"

    @field_validator("horizon", "warmup", mode="before")
    @classmethod
    def _hours(cls, v: Any) -> float:
        return to_hours(v)


class E1Spec(StrictModel):
    architectures: list[str]
    anomalies: list[str]
    access_scenario: str
    des: DESSpec
    verification_architectures: list[str]
    verification_anomalies: list[str]


class E2Spec(StrictModel):
    architectures: list[str]
    anomaly: str
    scenarios: list[str]
    closure_fraction_grid: list[float]
    closure_duration_grid_days: list[float]
    surface_architecture: str


class E3Spec(StrictModel):
    architecture: str
    anomaly: str
    access_scenario: str
    access_modes: list[Literal["realtime", "periodic", "none"]]
    regulator_review_periods_days: list[float]
    report_compliance: list[float]
    des: DESSpec


class E4Spec(StrictModel):
    architecture: str
    anomalies: list[str]
    access_scenario: str
    inspection_periods_days: list[float]
    des: DESSpec


class E5Spec(StrictModel):
    proof_test_intervals_months: list[float]
    ccf_betas: list[float]
    des_years: float
    des_replicates: int = Field(ge=1)


class SobolParameter(StrictModel):
    name: str
    group: Literal["design", "operator", "regulator", "environment", "component"]
    low: float
    high: float
    scale: Literal["log", "linear"] = "log"
    hypothetical: bool = True


class E6Spec(StrictModel):
    base_architecture: str
    anomaly: str
    access_scenario: str
    n_samples: int = Field(ge=64)
    bootstrap: int = Field(default=200, ge=10)
    parameters: list[SobolParameter]
    workers: int = Field(default=0, ge=0)
    schedule_phases: int = Field(default=16, ge=1)
    buffer_phases: int = Field(default=1, ge=1)


class E7Spec(StrictModel):
    architectures: list[str]
    access_scenario: str
    sensors: list[Literal["spt", "dpg"]]
    durations_hours: list[float]
    des: DESSpec
    t_max: float | None = None

    @field_validator("t_max", mode="before")
    @classmethod
    def _hours(cls, v: Any) -> float | None:
        return None if v is None else to_hours(v)


class ExperimentsSpec(StrictModel):
    e1: E1Spec
    e2: E2Spec
    e3: E3Spec
    e4: E4Spec
    e5: E5Spec
    e6: E6Spec
    e7: E7Spec


class RootConfig(StrictModel):
    """Top-level experiment configuration."""

    name: str
    seed: int
    results_dir: str = "results"
    numerics: NumericsSpec = NumericsSpec()
    components: ComponentsConfig
    architectures: dict[str, ArchitectureSpec]
    access_scenarios: dict[str, AccessScenarioSpec]
    oversight: OversightSpec
    anomalies: dict[str, AnomalySpec]
    sis: SISSpec
    experiments: ExperimentsSpec

    @model_validator(mode="after")
    def _hypothetical_labels(self) -> RootConfig:
        for key, sc in self.access_scenarios.items():
            if sc.hypothetical and not key.startswith("scenario_hypothetical_"):
                raise ValueError(f"hypothetical access scenario {key!r} must be named scenario_hypothetical_*")
        return self


def _deep_update(target: dict[str, Any], source: dict[str, Any]) -> dict[str, Any]:
    """Merge ``source`` into ``target``; nested mappings merge key by key, later values win."""
    for key, value in source.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _deep_update(target[key], value)
        else:
            target[key] = value
    return target


def _merge_includes(doc: dict[str, Any], base: Path) -> dict[str, Any]:
    """Resolve ``include: [file, ...]`` entries (mappings merge recursively, later files win)."""
    includes = doc.pop("include", [])
    merged: dict[str, Any] = {}
    for inc in includes:
        sub = yaml.safe_load((base / inc).read_text())
        _deep_update(merged, _merge_includes(sub, base))
    _deep_update(merged, doc)
    return merged


def load_config(path: str | Path) -> RootConfig:
    """Load and validate a configuration file (with includes relative to its folder)."""
    p = Path(path)
    doc = yaml.safe_load(p.read_text())
    doc = _merge_includes(doc, p.parent)
    return RootConfig.model_validate(doc)
