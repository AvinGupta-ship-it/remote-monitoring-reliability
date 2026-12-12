"""Discrete-event simulation of the monitoring-to-oversight chain (Section 1.B.5).

The base process (access states and component blocks) is simulated as a trajectory
over a long horizon with general failure and repair distributions. Anomalies are then
placed at random onset times and their awareness times are computed by an observer
that implements the same semantics as :class:`remotemon.markov.StageMachine`:
recording, buffered or live forwarding, alarm handling, operator review, reporting,
regulator data access and inspection. Because an anomaly does not alter the base
process, many anomalies share one trajectory; independent trajectories give
batch-mean standard errors.
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from typing import Literal

import numpy as np

from remotemon.architecture import ChainModel, Environment, RedundantBlock, TelemetryBlock
from remotemon.components import RepairTime, VisitLogistics
from remotemon.oversight import AnomalyParams, Clock, OversightParams

TimerMode = Literal["phase_type", "deterministic"]
RepairMode = Literal["markov", "general"]


@dataclass
class StepFunction:
    """Piecewise-constant boolean function given by change times and values."""

    times: np.ndarray  # ascending, times[0] == 0
    values: np.ndarray  # bool, value on [times[i], times[i+1])

    def at(self, t: float) -> bool:
        i = int(np.searchsorted(self.times, t, side="right")) - 1
        return bool(self.values[max(i, 0)])

    def first_true(self, t: float, before: float = math.inf) -> float:
        """First time >= t (and < before) at which the function is true, else inf."""
        i = int(np.searchsorted(self.times, t, side="right")) - 1
        i = max(i, 0)
        if self.values[i]:
            return t if t < before else math.inf
        nxt = np.nonzero(self.values[i + 1 :])[0]
        if nxt.size == 0:
            return math.inf
        tt = float(self.times[i + 1 + nxt[0]])
        return tt if tt < before else math.inf

    def next_change(self, t: float) -> float:
        """First change time strictly after t (inf if none)."""
        i = int(np.searchsorted(self.times, t, side="right"))
        return float(self.times[i]) if i < len(self.times) else math.inf

    @staticmethod
    def from_down_intervals(intervals: list[tuple[float, float]], horizon: float) -> StepFunction:
        times = [0.0]
        values = [True]
        for a, b in intervals:
            if b <= a:
                continue
            if a > times[-1]:
                times.append(a)
                values.append(False)
            else:
                values[-1] = False
            if b < horizon:
                times.append(b)
                values.append(True)
        return StepFunction(np.array(times), np.array(values, dtype=bool))

    @staticmethod
    def combine(funcs: list[StepFunction], op: Literal["and", "or"]) -> StepFunction:
        times = np.unique(np.concatenate([f.times for f in funcs]))
        vals = np.ones(len(times), dtype=bool) if op == "and" else np.zeros(len(times), dtype=bool)
        for f in funcs:
            idx = np.searchsorted(f.times, times, side="right") - 1
            v = f.values[np.maximum(idx, 0)]
            vals = (vals & v) if op == "and" else (vals | v)
        return StepFunction(times, vals)


# --------------------------------------------------------------------------- base process
def _sample_repair(rt: RepairTime, rng: np.random.Generator, mode: RepairMode) -> float:
    if mode == "markov" or rt.kind == "exponential":
        return float(rng.exponential(rt.mean_h)) if rt.mean_h > 0 else 0.0
    return float(rt.sample(rng)[0])


def _sample_fix(lg: VisitLogistics, rng: np.random.Generator, mode: RepairMode) -> float:
    if mode == "markov":
        return lg.fix_h
    rt = RepairTime(lg.fix_h, lg.fix_kind, lg.fix_phases, lg.fix_sigma_log)
    return float(rt.sample(rng)[0])


class EnvTrajectory:
    """Sampled access-state trajectory (exponential sojourns, cyclic states)."""

    def __init__(self, env: Environment, horizon: float, rng: np.random.Generator) -> None:
        self.env = env
        times = [0.0]
        states = [0]
        # start from the stationary distribution of the cyclic process
        s = int(rng.choice(env.n, p=env.stationary()))
        states[0] = s
        t = 0.0
        while env.n > 1:
            soj = env.sojourn_h[s]
            if not math.isfinite(soj):
                break
            t += float(rng.exponential(soj))
            if t >= horizon:
                break
            s = (s + 1) % env.n
            times.append(t)
            states.append(s)
        self.times = np.array(times)
        self.states = np.array(states, dtype=int)
        self.horizon = horizon

    def state_at(self, t: float) -> int:
        i = int(np.searchsorted(self.times, t, side="right")) - 1
        return int(self.states[max(i, 0)])

    def complete_job(self, start: float, rate_fn: RateFn, work: float) -> float:
        """Time at which accumulated work reaches ``work`` with rate rate_fn(state)."""
        t = start
        i = int(np.searchsorted(self.times, t, side="right")) - 1
        i = max(i, 0)
        remaining = work
        while True:
            s = int(self.states[i])
            seg_end = float(self.times[i + 1]) if i + 1 < len(self.times) else math.inf
            r = rate_fn(s)
            if r > 0:
                need = remaining / r
                if t + need <= seg_end:
                    return t + need
                remaining -= (seg_end - t) * r
            if not math.isfinite(seg_end):
                return math.inf
            t = seg_end
            i += 1


class RateFn:
    """Work rate per environment state for a site-visit repair job."""

    def __init__(self, env: Environment, lg: VisitLogistics, fix_h: float, mode: RepairMode) -> None:
        self.rates = []
        for e in range(env.n):
            if not env.accessible[e]:
                self.rates.append(0.0)
            else:
                total = lg.detect_h + lg.mobilize_h + env.access_h[e] + fix_h
                self.rates.append(1.0 / total if total > 0 else math.inf)
        self.mode = mode

    def __call__(self, s: int) -> float:
        return self.rates[s]


def simulate_redundant(
    block: RedundantBlock,
    env: EnvTrajectory,
    horizon: float,
    rng: np.random.Generator,
    mode: RepairMode,
) -> list[tuple[float, float]]:
    """Down intervals (all units failed) of a redundant block."""
    n = block.n
    lam = block.failure_rate
    beta = block.ccf_beta if n > 1 else 0.0
    comp = block.component

    def ttf() -> float:
        if lam == 0:
            return math.inf
        if mode == "general" and block.weibull_shape != 1.0:
            scale = (1.0 / ((1.0 - beta) * lam)) / math.gamma(1.0 + 1.0 / block.weibull_shape)
            return float(scale * rng.weibull(block.weibull_shape))
        return float(rng.exponential(1.0 / ((1.0 - beta) * lam)))

    def ccf_time(t: float) -> float:
        if beta * lam == 0:
            return math.inf
        return t + float(rng.exponential(1.0 / (beta * lam)))

    unit_fail = [ttf() for _ in range(n)]
    down = [False] * n
    job_end = math.inf
    next_ccf = ccf_time(0.0)
    intervals: list[tuple[float, float]] = []
    all_down_since: float | None = None
    t = 0.0
    while True:
        cand = [(unit_fail[i], 1, i) for i in range(n) if not down[i]]
        cand.append((job_end, 2, -1))
        cand.append((next_ccf, 3, -1))
        t, kind, i = min(cand)
        if t >= horizon:
            break
        if kind == 1 or kind == 3:
            if kind == 1:
                down[i] = True
                unit_fail[i] = math.inf
            else:
                next_ccf = ccf_time(t)
                for j in range(n):
                    if not down[j]:
                        down[j] = True
                        unit_fail[j] = math.inf
            if job_end == math.inf:
                work = float(rng.exponential(1.0)) if mode == "markov" else 1.0
                if comp.logistics is not None:
                    fix = _sample_fix(comp.logistics, rng, mode)
                    job_end = env.complete_job(t, RateFn(env.env, comp.logistics, fix, mode), work)
                else:
                    assert comp.repair is not None
                    job_end = t + _sample_repair(comp.repair, rng, mode)
            if all(down) and all_down_since is None:
                all_down_since = t
        else:
            for j in range(n):
                if down[j]:
                    down[j] = False
                    unit_fail[j] = t + ttf()
            job_end = math.inf
            if all_down_since is not None:
                intervals.append((all_down_since, t))
                all_down_since = None
    if all_down_since is not None:
        intervals.append((all_down_since, horizon))
    return intervals


def simulate_telemetry(
    block: TelemetryBlock,
    env: EnvTrajectory,
    horizon: float,
    rng: np.random.Generator,
    mode: RepairMode,
) -> list[tuple[float, float]]:
    """Down intervals (no path up) of the telemetry block.

    Events carry a per-path generation counter so that events scheduled before an
    equipment failure are discarded when the path is restored.
    """
    n = block.n
    beta = block.equipment_beta if n > 1 else 0.0
    lam_eq = block.equipment_rate
    state = [0] * n  # 0 up, 1 outage, 2 equipment failed
    gen = [0] * n
    # heap items: (time, kind, path, generation); kinds: 1 outage start, 2 outage end, 3 equipment failure
    heap: list[tuple[float, int, int, int]] = []

    def push_outage(t: float, p: int) -> None:
        if block.outage_rate > 0:
            heapq.heappush(heap, (t + float(rng.exponential(1.0 / block.outage_rate)), 1, p, gen[p]))

    def push_eq(t: float, p: int) -> None:
        if lam_eq > 0:
            dt = float(rng.exponential(1.0 / ((1.0 - beta) * lam_eq)))
            heapq.heappush(heap, (t + dt, 3, p, gen[p]))

    def fail_path(p: int) -> None:
        state[p] = 2
        gen[p] += 1

    for p in range(n):
        push_outage(0.0, p)
        push_eq(0.0, p)
    next_ccf = math.inf if beta * lam_eq == 0 else float(rng.exponential(1.0 / (beta * lam_eq)))
    job_end = math.inf
    intervals: list[tuple[float, float]] = []
    down_since: float | None = None
    while True:
        t_ev = heap[0][0] if heap else math.inf
        t = min(t_ev, job_end, next_ccf)
        if t >= horizon:
            break
        if t == job_end:
            for p in range(n):
                if state[p] == 2:
                    state[p] = 0
                    push_outage(t, p)
                    push_eq(t, p)
            job_end = math.inf
        elif t == next_ccf:
            next_ccf = t + float(rng.exponential(1.0 / (beta * lam_eq)))
            for p in range(n):
                if state[p] != 2:
                    fail_path(p)
            if job_end == math.inf:
                job_end = _start_tel_job(block, env, t, rng, mode)
        else:
            _, kind, p, g = heapq.heappop(heap)
            if g != gen[p] or state[p] == 2:
                continue
            if kind == 1 and state[p] == 0:
                state[p] = 1
                heapq.heappush(heap, (t + _sample_repair(block.outage_repair, rng, mode), 2, p, gen[p]))
            elif kind == 2 and state[p] == 1:
                state[p] = 0
                push_outage(t, p)
            elif kind == 3:
                fail_path(p)
                if job_end == math.inf:
                    job_end = _start_tel_job(block, env, t, rng, mode)
        up = any(s == 0 for s in state)
        if not up and down_since is None:
            down_since = t
        elif up and down_since is not None:
            intervals.append((down_since, t))
            down_since = None
    if down_since is not None:
        intervals.append((down_since, horizon))
    return intervals


def _start_tel_job(
    block: TelemetryBlock, env: EnvTrajectory, t: float, rng: np.random.Generator, mode: RepairMode
) -> float:
    work = float(rng.exponential(1.0)) if mode == "markov" else 1.0
    fix = _sample_fix(block.logistics, rng, mode)
    return env.complete_job(t, RateFn(env.env, block.logistics, fix, mode), work)


@dataclass
class Trajectory:
    """Indicator functions of one simulated base trajectory."""

    horizon: float
    env: EnvTrajectory
    up: dict[str, StepFunction]

    def rec_up(self, sensors: tuple[str, ...]) -> StepFunction:
        sens = StepFunction.combine([self.up[s] for s in sensors], "or")
        return StepFunction.combine([sens, self.up["logger"], self.up["power"]], "and")

    def auto_up(self, sensors: tuple[str, ...]) -> StepFunction:
        sens = StepFunction.combine([self.up[s] for s in sensors], "or")
        return StepFunction.combine([sens, self.up["power"]], "and")


def simulate_trajectory(chain: ChainModel, horizon: float, rng: np.random.Generator, mode: RepairMode) -> Trajectory:
    env = EnvTrajectory(chain.environment, horizon, rng)
    up: dict[str, StepFunction] = {}
    for name, block in chain.blocks.items():
        if isinstance(block, TelemetryBlock):
            iv = simulate_telemetry(block, env, horizon, rng, mode)
        else:
            iv = simulate_redundant(block, env, horizon, rng, mode)
        up[name] = StepFunction.from_down_intervals(iv, horizon)
    return Trajectory(horizon, env, up)


# --------------------------------------------------------------------------- observer
class Schedule:
    """Periodic schedule with a random phase, or the phase-type residual used by the exact evaluator.

    In ``deterministic`` mode the events are ``phase + n * period``; the residual time to the
    next event from an independent time point is then exactly Uniform(0, period). In
    ``phase_type`` mode the residual is drawn from the Coxian clock of the evaluator.
    """

    def __init__(self, period_h: float, mode: TimerMode, rng: np.random.Generator, phases: int) -> None:
        self.period = period_h
        self.mode = mode
        self.rng = rng
        self.phase = float(rng.uniform(0.0, period_h)) if math.isfinite(period_h) and period_h > 0 else 0.0
        self.clock = Clock.for_period(period_h, phases)

    def next_after(self, t: float) -> float:
        if not math.isfinite(self.period) or self.period <= 0:
            return math.inf
        if self.mode == "phase_type":
            return t + self.clock.sample(self.rng)
        k = math.ceil((t - self.phase) / self.period)
        return self.phase + k * self.period


def _erlang(rng: np.random.Generator, k: int, mean: float) -> float:
    if mean <= 0:
        return 0.0
    return float(rng.gamma(k, mean / k))


@dataclass
class ObservedAnomaly:
    t_auto: float
    t_op: float
    t_reg: float
    missed: bool


class Observer:
    """Computes awareness times for anomalies placed on a trajectory."""

    def __init__(
        self,
        traj: Trajectory,
        ov: OversightParams,
        anomaly: AnomalyParams,
        timer_mode: TimerMode,
        rng: np.random.Generator,
    ) -> None:
        self.traj = traj
        self.ov = ov
        self.an = anomaly
        self.mode = timer_mode
        self.rng = rng
        if anomaly.instrument_observable:
            self.rec = traj.rec_up(anomaly.sensors)
            self.auto = traj.auto_up(anomaly.sensors)
        else:
            never = StepFunction(np.array([0.0]), np.array([False]))
            self.rec = never
            self.auto = never
        self.tel = traj.up["tel"]
        self.live = StepFunction.combine([self.rec, self.tel], "and")
        k = ov.schedule_phases
        self.op_review = Schedule(ov.operator_review_h, timer_mode, rng, k)
        # the evaluator applies the inspection of a persistent anomaly as an exact uniform residual,
        # which is what a deterministic schedule with random phase gives
        insp_mode: TimerMode = "deterministic" if anomaly.persistent else timer_mode
        self.inspection = Schedule(ov.inspection_h, insp_mode, rng, ov.inspection_phases)
        self.reg_review = Schedule(ov.regulator_review_h, timer_mode, rng, k)
        self.submission = Schedule(ov.submission_period_h, timer_mode, rng, k)
        self.semiannual = Schedule(ov.semiannual_h, timer_mode, rng, k)

    def _buffer_h(self) -> float:
        b = self.ov.buffer_h
        if not math.isfinite(b) or b <= 0:
            return b
        if self.mode == "phase_type":
            return _erlang(self.rng, self.ov.buffer_phases, b)
        return b

    def observe(self, t0: float) -> ObservedAnomaly:
        ov, rng = self.ov, self.rng
        if self.an.persistent:
            t_end = math.inf
        else:
            assert self.an.duration_h is not None
            d = self.an.duration_h
            t_end = t0 + (_erlang(rng, ov.duration_phases, d) if self.mode == "phase_type" else d)
        # automatic action
        t_auto = self.auto.first_true(t0, t_end)
        # recording
        t_rec = self.rec.first_true(t0, t_end)
        if not math.isfinite(t_rec):
            if self.an.persistent:
                t_rec = math.inf
            else:
                return ObservedAnomaly(t_auto, math.inf, math.inf, True)
        # forwarding: live or buffered
        t_live = self.live.first_true(t_rec, t_end) if math.isfinite(t_rec) else math.inf
        t_buf = math.inf
        if math.isfinite(t_rec):
            if self.tel.at(t_rec):
                t_buf = t_rec
            else:
                b = self._buffer_h()
                if b > 0:
                    nxt = self.tel.first_true(t_rec)
                    if math.isfinite(nxt) and (nxt - t_rec) <= b:
                        t_buf = nxt
        t_fwd = min(t_live, t_buf)
        # inspection (evidence: persistent anomaly, or an archived record)
        t_insp = math.inf
        if self.an.persistent:
            t_insp = self.inspection.next_after(t0)
        elif math.isfinite(t_rec):
            t_insp = self.inspection.next_after(t_rec)
        # operator awareness through the alarm path
        t_alarm = math.inf
        if math.isfinite(t_fwd):
            t_alarm = t_fwd + _erlang(rng, ov.alarm_phases, ov.alarm_ack_h)
            if rng.uniform() < ov.p_missed_alarm:
                t_alarm = self.op_review.next_after(t_alarm)
        t_op = min(t_alarm, t_insp)
        # regulator: direct access
        t_direct = math.inf
        if math.isfinite(t_fwd):
            if ov.access_mode == "realtime":
                t_direct = self.reg_review.next_after(t_fwd)
            elif ov.access_mode == "periodic":
                t_sub = self.submission.next_after(t_fwd)
                if math.isfinite(t_sub):
                    t_direct = t_sub + float(rng.exponential(ov.submission_review_h))
        # regulator: operator report
        t_report = math.inf
        if math.isfinite(t_alarm):
            if rng.uniform() < ov.report_compliance:
                t_report = t_alarm + _erlang(rng, ov.report_phases, ov.report_delay_h)
            else:
                t_report = self.semiannual.next_after(t_alarm)
        t_reg = min(t_insp, t_direct, t_report)
        return ObservedAnomaly(t_auto - t0, t_op - t0, t_reg - t0, False)


@dataclass
class SimulationResult:
    """Batch-mean estimates from independent trajectories."""

    t_grid: np.ndarray
    f_auto: np.ndarray
    f_op: np.ndarray
    f_reg: np.ndarray
    se_f_op: np.ndarray
    se_f_reg: np.ndarray
    p_missed: float
    se_p_missed: float
    mean_op_h: float
    se_mean_op_h: float
    mean_reg_h: float
    se_mean_reg_h: float
    q95_op_h: float
    q90_reg_h: float
    q95_reg_h: float
    q99_reg_h: float
    n_anomalies: int
    n_trajectories: int
    unobserved_fraction: float
    per_batch_f_op: np.ndarray
    per_batch_f_reg: np.ndarray

    def cdf_at(self, which: str, t: float) -> float:
        f = {"auto": self.f_auto, "op": self.f_op, "reg": self.f_reg}[which]
        return float(np.interp(t, self.t_grid, f))

    def se_at(self, which: str, t: float) -> float:
        f = {"op": self.se_f_op, "reg": self.se_f_reg}[which]
        return float(np.interp(t, self.t_grid, f))


def simulate_awareness(
    chain: ChainModel,
    ov: OversightParams,
    anomaly: AnomalyParams,
    t_grid: np.ndarray,
    seed_seq: np.random.SeedSequence,
    trajectories: int,
    horizon_h: float,
    warmup_h: float,
    anomalies_per_trajectory: int,
    timer_mode: TimerMode = "deterministic",
    repair_mode: RepairMode = "general",
) -> SimulationResult:
    """Run independent trajectories (seeded by ``SeedSequence.spawn``) and aggregate."""
    children = seed_seq.spawn(trajectories)
    fo = np.zeros((trajectories, len(t_grid)))
    fr = np.zeros((trajectories, len(t_grid)))
    fa = np.zeros((trajectories, len(t_grid)))
    pm = np.zeros(trajectories)
    mo = np.zeros(trajectories)
    mr = np.zeros(trajectories)
    unobs = np.zeros(trajectories)
    all_op: list[np.ndarray] = []
    all_reg: list[np.ndarray] = []
    for k, cs in enumerate(children):
        rng = np.random.default_rng(cs)
        traj = simulate_trajectory(chain, horizon_h, rng, repair_mode)
        obs = Observer(traj, ov, anomaly, timer_mode, rng)
        live = obs.live
        # fraction of time unobserved over the trajectory (after warm-up)
        seg_t = np.append(live.times, horizon_h)
        seg = np.diff(seg_t)
        mask = seg_t[:-1] >= warmup_h
        unobs[k] = float(seg[mask & ~live.values].sum() / max(seg[mask].sum(), 1e-12))
        onsets = rng.uniform(warmup_h, horizon_h * 0.9, anomalies_per_trajectory)
        res = [obs.observe(float(t0)) for t0 in onsets]
        t_op = np.array([r.t_op for r in res])
        t_reg = np.array([r.t_reg for r in res])
        t_auto = np.array([r.t_auto for r in res])
        missed = np.array([r.missed for r in res])
        pm[k] = missed.mean()
        fo[k] = np.array([(t_op <= t).mean() for t in t_grid])
        fr[k] = np.array([(t_reg <= t).mean() for t in t_grid])
        fa[k] = np.array([(t_auto <= t).mean() for t in t_grid])
        aware_op = np.isfinite(t_op)
        aware_reg = np.isfinite(t_reg)
        mo[k] = t_op[aware_op].mean() if aware_op.any() else math.nan
        mr[k] = t_reg[aware_reg].mean() if aware_reg.any() else math.nan
        all_op.append(t_op[aware_op])
        all_reg.append(t_reg[aware_reg])
    sq = math.sqrt(trajectories)
    op_all = np.concatenate(all_op)
    reg_all = np.concatenate(all_reg)
    return SimulationResult(
        t_grid=t_grid,
        f_auto=fa.mean(axis=0),
        f_op=fo.mean(axis=0),
        f_reg=fr.mean(axis=0),
        se_f_op=fo.std(axis=0, ddof=1) / sq,
        se_f_reg=fr.std(axis=0, ddof=1) / sq,
        p_missed=float(pm.mean()),
        se_p_missed=float(pm.std(ddof=1) / sq),
        mean_op_h=float(np.nanmean(mo)),
        se_mean_op_h=float(np.nanstd(mo, ddof=1) / sq),
        mean_reg_h=float(np.nanmean(mr)),
        se_mean_reg_h=float(np.nanstd(mr, ddof=1) / sq),
        q95_op_h=float(np.quantile(op_all, 0.95)) if op_all.size else math.inf,
        q90_reg_h=float(np.quantile(reg_all, 0.90)) if reg_all.size else math.inf,
        q95_reg_h=float(np.quantile(reg_all, 0.95)) if reg_all.size else math.inf,
        q99_reg_h=float(np.quantile(reg_all, 0.99)) if reg_all.size else math.inf,
        n_anomalies=trajectories * anomalies_per_trajectory,
        n_trajectories=trajectories,
        unobserved_fraction=float(unobs.mean()),
        per_batch_f_op=fo,
        per_batch_f_reg=fr,
    )
