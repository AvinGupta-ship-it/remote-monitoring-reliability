"""Architectures compiled to block models shared by the Markov evaluator and the simulator.

An architecture is a declarative description (number of downhole gauges and surface
transmitters, number of telemetry paths, buffer size, power supply) that is compiled
into a :class:`ChainModel`: an access-state environment plus a set of blocks. Each
block exposes a small continuous-time Markov generator that may depend on the
environment state, and an indicator of whether the block is functioning.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import networkx as nx
import numpy as np

from remotemon.components import (
    Component,
    Hazard,
    RepairTime,
    SourceNote,
    SourceRank,
    VisitLogistics,
)
from remotemon.config import (
    AccessScenarioSpec,
    ArchitectureSpec,
    ComponentsConfig,
    ComponentSpec,
    TelemetrySpec,
)

BlockName = Literal["dpg", "spt", "logger", "power", "tel"]
BLOCK_ORDER: tuple[BlockName, ...] = ("dpg", "spt", "logger", "power", "tel")


@dataclass(frozen=True)
class Environment:
    """Markov-modulated access process (Section 1.B.2)."""

    names: tuple[str, ...]
    sojourn_h: tuple[float, ...]
    access_h: tuple[float, ...]
    accessible: tuple[bool, ...]
    hypothetical: bool = True

    @property
    def n(self) -> int:
        return len(self.names)

    def generator(self) -> np.ndarray:
        """Cyclic generator: state i -> i+1 (mod n) at rate 1 / sojourn_i."""
        n = self.n
        q = np.zeros((n, n))
        if n == 1:
            return q
        for i in range(n):
            r = 0.0 if not np.isfinite(self.sojourn_h[i]) else 1.0 / self.sojourn_h[i]
            q[i, (i + 1) % n] += r
            q[i, i] -= r
        return q

    def stationary(self) -> np.ndarray:
        """Stationary distribution of the access process."""
        if self.n == 1:
            return np.array([1.0])
        s = np.array(self.sojourn_h, dtype=float)
        if not np.all(np.isfinite(s)):
            out = np.where(np.isfinite(s), 0.0, 1.0)
            return out / out.sum()
        return s / s.sum()


@dataclass(frozen=True)
class RedundantBlock:
    """n identical units (1 or 2) with beta-factor common-cause failure and one repair job.

    States are (d, phase): d units down (0..n); phase is the Erlang phase of the repair job
    in progress (0..k-1). A single visit restores every failed unit.
    """

    name: str
    n: int
    failure_rate: float
    ccf_beta: float
    component: Component
    weibull_shape: float = 1.0

    @property
    def phases(self) -> int:
        return self.component.repair_phases()

    @property
    def n_states(self) -> int:
        return 1 + self.n * self.phases

    def index(self, d: int, phase: int) -> int:
        return 0 if d == 0 else 1 + (d - 1) * self.phases + phase

    def decode(self, s: int) -> tuple[int, int]:
        if s == 0:
            return 0, 0
        d, phase = divmod(s - 1, self.phases)
        return d + 1, phase

    def up(self, s: int) -> bool:
        d, _ = self.decode(s)
        return d < self.n

    def units_up(self, s: int) -> int:
        d, _ = self.decode(s)
        return self.n - d

    def generator(self, access_h: float, accessible: bool) -> np.ndarray:
        k = self.phases
        mu = self.component.repair_rate(access_h, accessible) * k
        lam = self.failure_rate
        q = np.zeros((self.n_states, self.n_states))
        for s in range(self.n_states):
            d, ph = self.decode(s)
            if d < self.n:
                if d == 0:
                    if self.n == 1:
                        q[s, self.index(1, 0)] += lam
                    else:
                        q[s, self.index(1, 0)] += self.n * (1.0 - self.ccf_beta) * lam
                        q[s, self.index(self.n, 0)] += self.ccf_beta * lam
                else:
                    q[s, self.index(d + 1, ph)] += (self.n - d) * lam
            if d > 0 and mu > 0:
                if ph < k - 1:
                    q[s, self.index(d, ph + 1)] += mu
                else:
                    q[s, 0] += mu
        np.fill_diagonal(q, 0.0)
        np.fill_diagonal(q, -q.sum(axis=1))
        return q


@dataclass(frozen=True)
class TelemetryBlock:
    """One or two telemetry paths; each path is up, in a carrier outage, or has failed equipment.

    Equipment failures need a site visit (beta-factor common cause between the two paths);
    carrier outages restore by themselves.
    """

    name: str
    n: int
    equipment_rate: float
    equipment_beta: float
    outage_rate: float
    outage_mean_h: float
    logistics: VisitLogistics
    component: Component
    outage_repair: RepairTime

    @property
    def n_states(self) -> int:
        return int(3**self.n)

    def decode(self, s: int) -> tuple[int, ...]:
        out = []
        for _ in range(self.n):
            out.append(s % 3)
            s //= 3
        return tuple(out)

    def encode(self, st: tuple[int, ...]) -> int:
        out = 0
        for i, v in enumerate(st):
            out += int(v) * 3**i
        return out

    def up(self, s: int) -> bool:
        return any(v == 0 for v in self.decode(s))

    def units_up(self, s: int) -> int:
        return sum(1 for v in self.decode(s) if v == 0)

    def generator(self, access_h: float, accessible: bool) -> np.ndarray:
        mu_eq = self.logistics.rate(access_h, accessible)
        mu_out = 0.0 if self.outage_mean_h == 0 else 1.0 / self.outage_mean_h
        q = np.zeros((self.n_states, self.n_states))
        for s in range(self.n_states):
            st = self.decode(s)
            # independent transitions per path
            for i, v in enumerate(st):
                if v == 0:
                    t = list(st)
                    t[i] = 1
                    q[s, self.encode(tuple(t))] += self.outage_rate
                    t[i] = 2
                    q[s, self.encode(tuple(t))] += (1.0 - self.equipment_beta) * self.equipment_rate
                elif v == 1:
                    t = list(st)
                    t[i] = 0
                    q[s, self.encode(tuple(t))] += mu_out
                    t[i] = 2
                    q[s, self.encode(tuple(t))] += self.equipment_rate
            # common-cause equipment failure of all paths not already failed
            if self.n > 1 and any(v != 2 for v in st):
                q[s, self.encode(tuple(2 for _ in st))] += self.equipment_beta * self.equipment_rate
            # one visit repairs all failed equipment (outages unaffected)
            if any(v == 2 for v in st) and mu_eq > 0:
                restored = tuple(0 if v == 2 else v for v in st)
                q[s, self.encode(restored)] += mu_eq
        np.fill_diagonal(q, 0.0)
        np.fill_diagonal(q, -q.sum(axis=1))
        return q


Block = RedundantBlock | TelemetryBlock


@dataclass(frozen=True)
class ChainModel:
    """Compiled architecture: environment plus blocks in :data:`BLOCK_ORDER`."""

    architecture_id: str
    environment: Environment
    blocks: dict[str, Block]
    buffer_h: float
    spec: ArchitectureSpec

    def block_list(self) -> list[Block]:
        return [self.blocks[b] for b in BLOCK_ORDER]

    def graph(self) -> nx.DiGraph:
        """Data-flow graph used for the chain schematic (Figure 1)."""
        g = nx.DiGraph()
        g.add_node("dpg", label=f"Downhole gauge x{self.spec.dpg_units}")
        g.add_node("spt", label=f"Surface transmitters x{self.spec.spt_units}")
        g.add_node("logger", label="Data logger / buffer")
        g.add_node("power", label=f"Power ({self.spec.power})")
        g.add_node("tel", label=f"Telemetry x{self.spec.telemetry_paths}")
        g.add_node("control", label="Operator control room")
        g.add_node("regulator", label="Regulator (AOGCC)")
        g.add_edges_from(
            [
                ("dpg", "logger"),
                ("spt", "logger"),
                ("power", "logger"),
                ("logger", "tel"),
                ("tel", "control"),
                ("control", "regulator"),
            ]
        )
        return g


def _component(name: str, spec: ComponentSpec) -> Component:
    src = SourceNote(
        spec.source.source_id,
        SourceRank(spec.source.rank),
        spec.source.citation,
        spec.source.hypothetical,
        spec.source.range_low,
        spec.source.range_high,
    )
    repair = None
    logistics = None
    if spec.repair is not None:
        repair = RepairTime(spec.repair.mean, spec.repair.kind, spec.repair.phases, spec.repair.sigma_log)
    if spec.logistics is not None:
        lg = spec.logistics
        logistics = VisitLogistics(lg.detect, lg.mobilize, lg.fix, lg.fix_phases, lg.fix_kind, lg.fix_sigma_log)
    return Component(
        name=name,
        hazard=Hazard(spec.failure_rate, spec.weibull_shape),
        repair=repair,
        logistics=logistics,
        ccf_beta=spec.ccf_beta,
        source=src,
    )


def _telemetry_component(spec: TelemetrySpec) -> tuple[Component, RepairTime]:
    lg = spec.logistics
    logistics = VisitLogistics(lg.detect, lg.mobilize, lg.fix, lg.fix_phases, lg.fix_kind, lg.fix_sigma_log)
    src = SourceNote(
        spec.source.source_id,
        SourceRank(spec.source.rank),
        spec.source.citation,
        spec.source.hypothetical,
        spec.source.range_low,
        spec.source.range_high,
    )
    comp = Component(
        name="telemetry",
        hazard=Hazard(spec.equipment_failure_rate),
        logistics=logistics,
        ccf_beta=spec.equipment_ccf_beta,
        source=src,
    )
    outage = RepairTime(spec.outage_mean, spec.outage_kind, 1, spec.outage_sigma_log)
    return comp, outage


def build_environment(spec: AccessScenarioSpec) -> Environment:
    """Compile an access scenario to an :class:`Environment`."""
    return Environment(
        names=tuple(s.name for s in spec.states),
        sojourn_h=tuple(s.mean_sojourn for s in spec.states),
        access_h=tuple(s.access_time for s in spec.states),
        accessible=tuple(s.accessible for s in spec.states),
        hypothetical=spec.hypothetical,
    )


@dataclass
class ParameterOverrides:
    """Multiplicative or absolute overrides used by the sensitivity analysis."""

    rate_multipliers: dict[str, float] = field(default_factory=dict)
    buffer_h: float | None = None
    telemetry_outage_mean_h: float | None = None
    telemetry_outage_rate: float | None = None
    visit_mobilize_h: float | None = None
    visit_fix_h: float | None = None
    workover_fix_h: float | None = None
    ccf_beta: float | None = None
    grid_restore_h: float | None = None


def build_chain(
    arch_id: str,
    arch: ArchitectureSpec,
    components: ComponentsConfig,
    scenario: AccessScenarioSpec,
    overrides: ParameterOverrides | None = None,
) -> ChainModel:
    """Compile an architecture, component set and access scenario into a chain model."""
    ov = overrides or ParameterOverrides()
    env = build_environment(scenario)

    def adj(spec: ComponentSpec, key: str, is_workover: bool = False) -> ComponentSpec:
        upd: dict[str, object] = {}
        m = ov.rate_multipliers.get(key, 1.0)
        if m != 1.0:
            upd["failure_rate"] = spec.failure_rate * m
        if ov.ccf_beta is not None and spec.ccf_beta > 0:
            upd["ccf_beta"] = ov.ccf_beta
        if spec.logistics is not None and (
            ov.visit_mobilize_h is not None or ov.visit_fix_h is not None or ov.workover_fix_h is not None
        ):
            lg = spec.logistics.model_copy()
            if ov.visit_mobilize_h is not None:
                lg = lg.model_copy(update={"mobilize": ov.visit_mobilize_h})
            if is_workover and ov.workover_fix_h is not None:
                lg = lg.model_copy(update={"fix": ov.workover_fix_h})
            elif not is_workover and ov.visit_fix_h is not None:
                lg = lg.model_copy(update={"fix": ov.visit_fix_h})
            upd["logistics"] = lg
        if spec.repair is not None and key == "grid_power" and ov.grid_restore_h is not None:
            upd["repair"] = spec.repair.model_copy(update={"mean": ov.grid_restore_h})
        return spec.model_copy(update=upd) if upd else spec

    dpg_spec = adj(components.downhole_gauge, "downhole_gauge", is_workover=True)
    spt_spec = adj(components.surface_transmitter, "surface_transmitter")
    log_spec = adj(components.data_logger, "data_logger")
    grid_spec = adj(components.grid_power, "grid_power")
    hyb_spec = adj(components.hybrid_power_unit, "hybrid_power_unit")

    dpg = _component("downhole_gauge", dpg_spec)
    spt = _component("surface_transmitter", spt_spec)
    logger = _component("data_logger", log_spec)
    blocks: dict[str, Block] = {}
    blocks["dpg"] = RedundantBlock(
        "dpg", arch.dpg_units, dpg.hazard.rate_per_h, dpg.ccf_beta, dpg, dpg.hazard.weibull_shape
    )
    blocks["spt"] = RedundantBlock(
        "spt", arch.spt_units, spt.hazard.rate_per_h, spt.ccf_beta, spt, spt.hazard.weibull_shape
    )
    blocks["logger"] = RedundantBlock("logger", 1, logger.hazard.rate_per_h, 0.0, logger)
    if arch.power == "grid":
        grid = _component("grid_power", grid_spec)
        blocks["power"] = RedundantBlock("power", 1, grid.hazard.rate_per_h, 0.0, grid)
    else:
        hyb = _component("hybrid_power_unit", hyb_spec)
        blocks["power"] = RedundantBlock("power", 2, hyb.hazard.rate_per_h, hyb.ccf_beta, hyb)
    tel_spec = components.telemetry
    tupd: dict[str, object] = {}
    m = ov.rate_multipliers.get("telemetry", 1.0)
    if m != 1.0:
        tupd["equipment_failure_rate"] = tel_spec.equipment_failure_rate * m
    if ov.telemetry_outage_mean_h is not None:
        tupd["outage_mean"] = ov.telemetry_outage_mean_h
    if ov.telemetry_outage_rate is not None:
        tupd["outage_rate"] = ov.telemetry_outage_rate
    if ov.ccf_beta is not None and tel_spec.equipment_ccf_beta > 0:
        tupd["equipment_ccf_beta"] = ov.ccf_beta
    if ov.visit_mobilize_h is not None or ov.visit_fix_h is not None:
        lg = tel_spec.logistics
        if ov.visit_mobilize_h is not None:
            lg = lg.model_copy(update={"mobilize": ov.visit_mobilize_h})
        if ov.visit_fix_h is not None:
            lg = lg.model_copy(update={"fix": ov.visit_fix_h})
        tupd["logistics"] = lg
    if tupd:
        tel_spec = tel_spec.model_copy(update=tupd)
    tel_comp, outage = _telemetry_component(tel_spec)
    assert tel_comp.logistics is not None
    blocks["tel"] = TelemetryBlock(
        "tel",
        arch.telemetry_paths,
        tel_spec.equipment_failure_rate,
        tel_spec.equipment_ccf_beta,
        tel_spec.outage_rate,
        tel_spec.outage_mean,
        tel_comp.logistics,
        tel_comp,
        outage,
    )
    buffer_h = arch.buffer_hours if ov.buffer_h is None else ov.buffer_h
    return ChainModel(arch_id, env, blocks, buffer_h, arch)
