"""Exact analysis of the monitoring-to-oversight chain as a continuous-time Markov chain.

The base chain is the product of the access-state process and the component blocks
(Section 1.B.4). The awareness chain augments each base state with the stage of the
anomaly-observation process up to the moment the record reaches the control room. From
that moment on nothing depends on the field state, so the downstream stages (alarm
handling, operator review, reporting, regulator data access, semi-annual report) are
lumped over the base state. Periodic schedules are phase-type clocks
(:class:`remotemon.oversight.Clock`); the inspection of a persistent anomaly, which is
independent of everything else in the chain, is applied exactly as a uniform residual.
Transient probabilities are computed by uniformization; means and absorption
probabilities by sparse LU solves.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla
from scipy.stats import poisson

from remotemon.architecture import BLOCK_ORDER, ChainModel
from remotemon.oversight import AnomalyParams, Clock, OversightParams


@dataclass
class BaseChain:
    """Product chain of environment and blocks with stationary distribution and indicators."""

    q: sp.csr_matrix
    pi: np.ndarray
    n_env: int
    n_blocks: int
    env_index: np.ndarray
    block_index: dict[str, np.ndarray]
    block_up: dict[str, np.ndarray]
    block_units_up: dict[str, np.ndarray]
    uniform_rate: float

    @property
    def n(self) -> int:
        return self.n_env * self.n_blocks

    def indicator(self, name: str) -> np.ndarray:
        return self.block_up[name]


def stationary_distribution(q: sp.spmatrix) -> np.ndarray:
    """Solve pi Q = 0, sum(pi) = 1 for an irreducible generator (sparse)."""
    n = q.shape[0]
    if n == 1:
        return np.array([1.0])
    a = sp.csc_matrix(q.T.tocsc(), dtype=float)
    a = sp.lil_matrix(a)
    a[n - 1, :] = 1.0
    b = np.zeros(n)
    b[n - 1] = 1.0
    x = spla.spsolve(sp.csc_matrix(a), b)
    x = np.asarray(x, dtype=float)
    x[x < 0] = 0.0
    return x / x.sum()


def kron_sum(a: sp.csr_matrix, b: sp.csr_matrix) -> sp.csr_matrix:
    """Kronecker sum with ``a`` as the major index: kron(a, I_b) + kron(I_a, b)."""
    na, nb = a.shape[0], b.shape[0]
    out = sp.kron(a, sp.identity(nb, format="csr"), format="csr") + sp.kron(
        sp.identity(na, format="csr"), b, format="csr"
    )
    return sp.csr_matrix(out)


def build_base_chain(chain: ChainModel) -> BaseChain:
    """Assemble the base generator as Kronecker sums per environment state."""
    env = chain.environment
    blocks = chain.block_list()
    sizes = [b.n_states for b in blocks]
    n_b = int(np.prod(sizes))
    per_env: list[sp.csr_matrix] = []
    for e in range(env.n):
        acc: sp.csr_matrix | None = None
        for b in blocks:
            g = sp.csr_matrix(b.generator(env.access_h[e], env.accessible[e]))
            acc = g if acc is None else kron_sum(acc, g)
        assert acc is not None
        per_env.append(acc)
    q = sp.block_diag(per_env, format="csr")
    if env.n > 1:
        q = q + sp.kron(sp.csr_matrix(env.generator()), sp.identity(n_b, format="csr"), format="csr")
    q = sp.csr_matrix(q)
    pi = stationary_distribution(q)
    idx = np.indices(sizes).reshape(len(sizes), -1)
    block_index: dict[str, np.ndarray] = {}
    block_up: dict[str, np.ndarray] = {}
    block_units: dict[str, np.ndarray] = {}
    for k, (name, b) in enumerate(zip(BLOCK_ORDER, blocks, strict=True)):
        bi = np.tile(idx[k], env.n)
        block_index[name] = bi
        up = np.array([b.up(s) for s in range(b.n_states)], dtype=bool)
        units = np.array([b.units_up(s) for s in range(b.n_states)], dtype=int)
        block_up[name] = up[bi]
        block_units[name] = units[bi]
    env_index = np.repeat(np.arange(env.n), n_b)
    diag = -q.diagonal()
    return BaseChain(
        q=q,
        pi=pi,
        n_env=env.n,
        n_blocks=n_b,
        env_index=env_index,
        block_index=block_index,
        block_up=block_up,
        block_units_up=block_units,
        uniform_rate=float(diag.max()) if diag.size else 0.0,
    )


class Stage(NamedTuple):
    """Stage of the observation process before the record reaches the control room.

    sig: remaining Erlang phases of the anomaly signal (-1 persistent, 0 ended)
    rec: 1 once the anomaly has been recorded at the site
    buf: consumed buffer phases while a record waits for telemetry (k_B = overflowed)
    insp: phase of the inspection clock started at recording (transient anomalies only; 0 = off)
    """

    sig: int
    rec: int
    buf: int
    insp: int


# Downstream (field-independent) states:
#   ("fwd", op, rclk, insp)  record in the control room; op 1..k_A alarm phases, k_A + j missed alarm
#                             waiting for the operator review clock in phase j
#   ("cmp", ph, rclk, insp)  operator aware, compliant 24-hour report in Erlang phase ph
#   ("semi", m, rclk, insp)  operator aware, no 24-hour report, semi-annual clock in phase m
#   ("reg",)                 regulator aware (absorbing)
#   ("lost",)                transient anomaly ended unrecorded (absorbing)
# rclk: regulator data-access clock phase (0 none; 1..k review or submission clock; k + 1 submitted,
# waiting for the review of the submission).


class Down(NamedTuple):
    """Downstream state; ``a`` is the alarm/review phase, report phase or semi-annual clock phase."""

    kind: str
    a: int
    rclk: int
    insp: int


REG = Down("reg", 0, 0, 0)
LOST = Down("lost", 0, 0, 0)


class StageMachine:
    """Symbolic transition structure of the observation process."""

    def __init__(self, anomaly: AnomalyParams, ov: OversightParams) -> None:
        self.anomaly = anomaly
        self.ov = ov
        self.persistent = anomaly.persistent
        self.k_b = ov.buffer_phases if (math.isfinite(ov.buffer_h) and ov.buffer_h > 0) else 1
        self.k_a = ov.alarm_phases
        self.k_d = ov.duration_phases
        self.k_r = ov.report_phases
        self.buffer_rate = 0.0
        if math.isfinite(ov.buffer_h) and ov.buffer_h > 0:
            self.buffer_rate = self.k_b / ov.buffer_h
        self.sig_rate = 0.0
        if not anomaly.persistent:
            assert anomaly.duration_h is not None
            self.sig_rate = self.k_d / anomaly.duration_h
        if ov.alarm_ack_h <= 0 or ov.report_delay_h <= 0:
            raise ValueError("alarm handling and report delays must be positive")
        self.alarm_rate = self.k_a / ov.alarm_ack_h
        self.report_rate = self.k_r / ov.report_delay_h
        k = ov.schedule_phases
        self.op_clock = Clock.for_period(ov.operator_review_h, k)
        self.semi_clock = Clock.for_period(ov.semiannual_h, k)
        if ov.access_mode == "realtime":
            self.reg_clock = Clock.for_period(ov.regulator_review_h, k)
        elif ov.access_mode == "periodic":
            self.reg_clock = Clock.for_period(ov.submission_period_h, k)
        else:
            self.reg_clock = Clock(0, 0.0)
        self.sub_review_rate = 0.0
        if ov.access_mode == "periodic" and math.isfinite(ov.submission_review_h) and ov.submission_review_h > 0:
            self.sub_review_rate = 1.0 / ov.submission_review_h
        # inspection: exact uniform residual for persistent anomalies (independent of the chain),
        # phase-type clock started at recording for transient anomalies
        self.insp_clock = Clock(0, 0.0)
        if not anomaly.persistent:
            self.insp_clock = Clock.for_period(ov.inspection_h, ov.inspection_phases)
        self.rclk0 = 1 if self.reg_clock.active else 0
        self.pre: list[Stage] = []
        self.pre_index: dict[Stage, int] = {}
        self.down: list[Down] = []
        self.down_index: dict[Down, int] = {}
        self._enumerate()

    # ------------------------------------------------------------------ upstream
    def initial(self) -> Stage:
        sig = -1 if self.persistent else self.k_d
        return Stage(sig=sig, rec=0, buf=0, insp=0)

    def instant(self, s: Stage, c: int) -> Stage | Down:
        """Apply the instantaneous consequences of base-state class ``c`` to stage ``s``.

        Class c = 2 * rec_up + tel_up, where rec_up means a relevant sensor, the logger and the
        power supply are up and tel_up means at least one telemetry path is up.
        """
        rec_up = bool(c >> 1)
        tel_up = bool(c & 1)
        sig_on = s.sig != 0
        rec, buf, insp = s.rec, s.buf, s.insp
        if sig_on and rec_up and not rec:
            rec = 1
            insp = 1 if self.insp_clock.active else 0
        if tel_up and rec:
            live = sig_on and rec_up
            if live or buf < self.k_b:
                return Down("fwd", 1, self.rclk0, insp)
        if rec and not tel_up and self.ov.buffer_h <= 0:
            buf = self.k_b  # no buffer: a record not forwarded live is not forwarded later
        if not sig_on and not rec:
            return LOST
        return Stage(sig=s.sig, rec=rec, buf=buf, insp=insp)

    def transitions(self, s: Stage, c: int) -> list[tuple[Stage | Down, float]]:
        """Stage transitions (target, rate) from upstream stage ``s`` under class ``c``."""
        out: list[tuple[Stage | Down, float]] = []
        tel_up = bool(c & 1)
        if s.sig > 0 and self.sig_rate > 0:
            out.append((self.instant(s._replace(sig=s.sig - 1), c), self.sig_rate))
        if s.rec and s.buf < self.k_b and not tel_up and self.buffer_rate > 0:
            out.append((self.instant(s._replace(buf=s.buf + 1), c), self.buffer_rate))
        if s.insp > 0:
            adv, fire = self.insp_clock.steps(s.insp)
            if adv > 0:
                out.append((s._replace(insp=s.insp + 1), adv))
            if fire > 0:
                out.append((REG, fire))
        return out

    # ---------------------------------------------------------------- downstream
    def _aware(self, rclk: int, insp: int, rate: float) -> list[tuple[Down, float]]:
        p_c = self.ov.report_compliance
        out: list[tuple[Down, float]] = []
        if p_c > 0:
            out.append((Down("cmp", 1, rclk, insp), rate * p_c))
        if p_c < 1:
            out.append((Down("semi", 1, rclk, insp), rate * (1.0 - p_c)))
        return out

    def down_transitions(self, d: Down) -> list[tuple[Down, float]]:
        if d in (REG, LOST):
            return []
        kind, a, rclk, insp = d
        out: list[tuple[Down, float]] = []
        if rclk > 0:
            if rclk <= self.reg_clock.phases:
                adv, fire = self.reg_clock.steps(rclk)
                if adv > 0:
                    out.append((Down(kind, a, rclk + 1, insp), adv))
                if fire > 0:
                    if self.ov.access_mode == "realtime" or self.sub_review_rate <= 0:
                        out.append((REG, fire))
                    else:
                        out.append((Down(kind, a, self.reg_clock.phases + 1, insp), fire))
            else:
                out.append((REG, self.sub_review_rate))
        if insp > 0:
            adv, fire = self.insp_clock.steps(insp)
            if adv > 0:
                out.append((Down(kind, a, rclk, insp + 1), adv))
            if fire > 0:
                out.append((REG, fire))
        if kind == "fwd":
            if a <= self.k_a:
                if a < self.k_a:
                    out.append((Down("fwd", a + 1, rclk, insp), self.alarm_rate))
                else:
                    p_m = self.ov.p_missed_alarm
                    if p_m < 1.0:
                        out.extend(self._aware(rclk, insp, self.alarm_rate * (1.0 - p_m)))
                    if p_m > 0.0:
                        out.append((Down("fwd", self.k_a + 1, rclk, insp), self.alarm_rate * p_m))
            else:
                adv, fire = self.op_clock.steps(a - self.k_a)
                if adv > 0:
                    out.append((Down("fwd", a + 1, rclk, insp), adv))
                if fire > 0:
                    out.extend(self._aware(rclk, insp, fire))
        elif kind == "cmp":
            if a < self.k_r:
                out.append((Down("cmp", a + 1, rclk, insp), self.report_rate))
            else:
                out.append((REG, self.report_rate))
        elif kind == "semi":
            adv, fire = self.semi_clock.steps(a)
            if adv > 0:
                out.append((Down("semi", a + 1, rclk, insp), adv))
            if fire > 0:
                out.append((REG, fire))
        return out

    def is_pre(self, d: Down) -> bool:
        """Downstream states in which the operator is not yet aware."""
        return d.kind == "fwd"

    # --------------------------------------------------------------- enumeration
    def _add_down(self, d: Down, frontier: list[Down]) -> None:
        if d not in self.down_index:
            self.down_index[d] = len(self.down)
            self.down.append(d)
            frontier.append(d)

    def _enumerate(self) -> None:
        down_frontier: list[Down] = []
        frontier: list[Stage] = []

        def add_pre(t: Stage | Down) -> None:
            if isinstance(t, Stage):
                if t not in self.pre_index:
                    self.pre_index[t] = len(self.pre)
                    self.pre.append(t)
                    frontier.append(t)
            else:
                self._add_down(t, down_frontier)

        for c in range(4):
            add_pre(self.instant(self.initial(), c))
        while frontier:
            s = frontier.pop()
            for c in range(4):
                add_pre(self.instant(s, c))
                for tgt, _rate in self.transitions(s, c):
                    add_pre(tgt)
        self._add_down(REG, down_frontier)
        self._add_down(LOST, down_frontier)
        while down_frontier:
            d = down_frontier.pop()
            for tgt, _ in self.down_transitions(d):
                self._add_down(tgt, down_frontier)


@dataclass
class AwarenessResult:
    """Distributions and summary quantities for one architecture and anomaly type."""

    t_grid: np.ndarray
    f_auto: np.ndarray
    f_op: np.ndarray
    f_reg: np.ndarray
    p_missed: float
    p_auto_eventual: float
    mean_auto_h: float
    mean_op_h: float
    mean_reg_h: float
    unobserved_fraction: float
    sensor_unavailability: float
    live_path_unavailability: float
    n_states: int
    uniform_rate: float
    n_terms: int

    def quantile(self, which: str, p: float) -> float:
        """Latency quantile (hours) conditional on eventual awareness."""
        f = {"auto": self.f_auto, "op": self.f_op, "reg": self.f_reg}[which]
        fmax = f[-1]
        if fmax <= 0:
            return math.inf
        target = p * fmax
        if target > f[-1]:
            return math.inf
        return float(np.interp(target, f, self.t_grid))

    def cdf_at(self, which: str, t: float) -> float:
        f = {"auto": self.f_auto, "op": self.f_op, "reg": self.f_reg}[which]
        return float(np.interp(t, self.t_grid, f))


def time_grid(t_min: float, t_max: float, n: int) -> np.ndarray:
    """Log-spaced evaluation grid including the reporting horizons of Section 1.B.7."""
    g = np.geomspace(t_min, t_max, n)
    anchors = np.array([1.0, 24.0, 168.0, 720.0, 4380.0])
    anchors = anchors[anchors <= t_max]
    return np.unique(np.concatenate([[0.0], g, anchors]))


def transient_functionals(
    q: sp.csr_matrix,
    p0: np.ndarray,
    t_grid: np.ndarray,
    functionals: np.ndarray,
    tol: float = 1e-10,
    vector_times: np.ndarray | None = None,
) -> tuple[np.ndarray, float, int, np.ndarray]:
    """Compute sum_i f_k[i] p_i(t) for each t by uniformization.

    ``functionals`` has shape (n_functionals, n_states). Returns an array of shape
    (n_functionals, len(t_grid)), the uniformization rate, the number of terms and the
    full state distributions at ``vector_times`` (shape (len(vector_times), n_states)).
    """
    n = q.shape[0]
    vt = np.zeros(0) if vector_times is None else np.asarray(vector_times, dtype=float)
    diag = -q.diagonal()
    lam = float(diag.max()) * 1.0000001 if n > 0 else 0.0
    if lam <= 0:
        vals = functionals @ p0
        return np.tile(vals[:, None], (1, len(t_grid))), 0.0, 1, np.tile(p0[None, :], (len(vt), 1))
    pmat = sp.csr_matrix(q / lam + sp.identity(n, format="csr"))
    pmat_t = sp.csr_matrix(pmat.T)
    t_max = float(max(float(t_grid.max()), float(np.max(vt)) if vt.size else 0.0))
    lt_max = lam * t_max
    n_max = int(lt_max + 12.0 * math.sqrt(lt_max + 1.0) + 30)
    v = p0.copy()
    fvals = np.empty((n_max + 1, functionals.shape[0]))
    fvals[0] = functionals @ v
    w_vec = np.zeros((len(vt), n))
    w_pmf = poisson.pmf(np.arange(n_max + 1)[:, None], lam * vt[None, :]) if vt.size else np.zeros((n_max + 1, 0))
    if vt.size:
        w_vec += w_pmf[0][:, None] * v[None, :]
    for k in range(1, n_max + 1):
        v = pmat_t @ v
        fvals[k] = functionals @ v
        if vt.size:
            w_vec += w_pmf[k][:, None] * v[None, :]
    out = np.empty((functionals.shape[0], len(t_grid)))
    ks = np.arange(n_max + 1)
    for j, t in enumerate(t_grid):
        w = poisson.pmf(ks, lam * t)
        out[:, j] = w @ fvals
    return out, lam, n_max + 1, w_vec


def prune_unreachable(q: sp.csr_matrix, p0: np.ndarray) -> tuple[sp.csr_matrix, np.ndarray, np.ndarray]:
    """Drop states not reachable from the support of ``p0``; returns (q, p0, kept indices)."""
    from scipy.sparse.csgraph import breadth_first_order

    start = np.nonzero(p0 > 0)[0]
    if start.size == 0:
        return q, p0, np.arange(q.shape[0])
    n = q.shape[0]
    adj = sp.csr_matrix(q)
    adj.data = np.ones_like(adj.data)
    root = sp.coo_matrix((np.ones(start.size), (np.zeros(start.size, dtype=int), start + 1)), shape=(n + 1, n + 1))
    rows = np.concatenate([root.row, adj.tocoo().row + 1])
    cols = np.concatenate([root.col, adj.tocoo().col + 1])
    g = sp.csr_matrix((np.ones(rows.size), (rows, cols)), shape=(n + 1, n + 1))
    order = breadth_first_order(g, 0, directed=True, return_predecessors=False)
    keep = np.sort(order[order > 0] - 1)
    return sp.csr_matrix(q[keep][:, keep]), p0[keep], keep


def absorption_quantities(
    q_trans: sp.csr_matrix,
    r_target: np.ndarray,
    p0: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, float, float]:
    """Expected sojourn times g, absorption probabilities h and the resulting mean.

    ``q_trans`` is the sub-generator over transient states, ``r_target`` the rate from each
    transient state into the absorbing set of interest. Returns (g, h, P(absorb), E[T; absorb]).
    """
    n = q_trans.shape[0]
    if n == 0:
        return np.zeros(0), np.zeros(0), 0.0, 0.0
    lu = spla.splu(sp.csc_matrix(-q_trans))
    g = np.asarray(lu.solve(p0, trans="T"), dtype=float).ravel()
    h = np.clip(np.asarray(lu.solve(r_target), dtype=float).ravel(), 0.0, 1.0)
    return g, h, float(p0 @ h), float(g @ h)


def truncated_mean(lu: spla.SuperLU, p0: np.ndarray, w_t: np.ndarray, indicator: np.ndarray, period_h: float) -> float:
    """E[min(X, U)] for the sojourn time X in the states of ``indicator`` and U ~ Uniform(0, T).

    With A the transient sub-generator, y = (-A)^{-1} 1_set and z = (-A)^{-1} y,
    E[min(X, U)] = p0 . y - (p0 - w) . z / T, where w is the state distribution at time T.
    """
    y = np.asarray(lu.solve(indicator.astype(float)), dtype=float).ravel()
    mean_x = float(p0 @ y)
    if not math.isfinite(period_h):
        return mean_x
    z = np.asarray(lu.solve(y), dtype=float).ravel()
    return mean_x - float((p0 - w_t) @ z) / period_h


class MarkovEvaluator:
    """Exact evaluator for one chain model and oversight parameter set."""

    def __init__(
        self,
        chain: ChainModel,
        oversight: OversightParams,
        t_max: float = 17520.0,
        grid_points: int = 240,
        t_min: float = 0.05,
        tol: float = 1e-10,
    ) -> None:
        self.chain = chain
        self.ov = oversight
        self.base = build_base_chain(chain)
        self.t_grid = time_grid(t_min, t_max, grid_points)
        self.tol = tol

    # ----------------------------------------------------------------- indicators
    def sensor_up(self, sensors: tuple[str, ...], observable: bool = True) -> np.ndarray:
        up = np.zeros(self.base.n, dtype=bool)
        if not observable:
            return up
        for s in sensors:
            up |= self.base.block_up[s]
        return up

    def rec_up(self, sensors: tuple[str, ...], observable: bool = True) -> np.ndarray:
        out: np.ndarray = (
            self.sensor_up(sensors, observable) & self.base.block_up["logger"] & self.base.block_up["power"]
        )
        return out

    def auto_up(self, sensors: tuple[str, ...], observable: bool = True) -> np.ndarray:
        out: np.ndarray = self.sensor_up(sensors, observable) & self.base.block_up["power"]
        return out

    def tel_up(self) -> np.ndarray:
        return self.base.block_up["tel"]

    # ----------------------------------------------------------------- evaluation
    def evaluate(self, anomaly: AnomalyParams) -> AwarenessResult:
        if anomaly.persistent and not anomaly.instrument_observable:
            return self._inspection_only(anomaly)
        sm = StageMachine(anomaly, self.ov)
        base = self.base
        nb = base.n
        rec_up = self.rec_up(anomaly.sensors, anomaly.instrument_observable)
        tel_up = self.tel_up()
        cls = (rec_up.astype(int) << 1) | tel_up.astype(int)
        n_pre = len(sm.pre)
        n_down = len(sm.down)
        off_down = nb * n_pre
        n_tot = off_down + n_down

        def gindex(t: Stage | Down, b: np.ndarray) -> np.ndarray:
            """Global index of a stage (per base state ``b``) or of a downstream state."""
            if isinstance(t, Stage):
                return b * n_pre + sm.pre_index[t]
            return np.full(b.shape, off_down + sm.down_index[t])

        # instant table: for stage i under class c, the target is a stage (kind 0) or a downstream state
        t_kind = np.zeros((n_pre, 4), dtype=np.int64)
        t_idx = np.zeros((n_pre, 4), dtype=np.int64)
        for i, s in enumerate(sm.pre):
            for c in range(4):
                tgt = sm.instant(s, c)
                if isinstance(tgt, Stage):
                    t_idx[i, c] = sm.pre_index[tgt]
                else:
                    t_kind[i, c] = 1
                    t_idx[i, c] = sm.down_index[tgt]
        rows: list[np.ndarray] = []
        cols: list[np.ndarray] = []
        vals: list[np.ndarray] = []
        # base transitions carried into every upstream stage
        coo = sp.coo_matrix(base.q)
        off = coo.row != coo.col
        br, bc, bv = coo.row[off], coo.col[off], coo.data[off]
        s_idx = np.arange(n_pre)
        kind = t_kind[s_idx[None, :], cls[bc][:, None]]
        idx = t_idx[s_idx[None, :], cls[bc][:, None]]
        rows.append((br[:, None] * n_pre + s_idx[None, :]).ravel())
        cols.append(np.where(kind == 0, bc[:, None] * n_pre + idx, off_down + idx).ravel())
        vals.append(np.repeat(bv, n_pre))
        # stage transitions by class
        for c in range(4):
            b_in = np.nonzero(cls == c)[0]
            if b_in.size == 0:
                continue
            for i, s in enumerate(sm.pre):
                for tgt, rate in sm.transitions(s, c):
                    if rate <= 0:
                        continue
                    rows.append(b_in * n_pre + i)
                    cols.append(gindex(tgt, b_in))
                    vals.append(np.full(b_in.size, rate))
        # downstream transitions
        d_rows: list[int] = []
        d_cols: list[int] = []
        d_vals: list[float] = []
        for j, d in enumerate(sm.down):
            for tgt, rate in sm.down_transitions(d):
                if rate <= 0:
                    continue
                d_rows.append(off_down + j)
                d_cols.append(off_down + sm.down_index[tgt])
                d_vals.append(rate)
        rows.append(np.array(d_rows, dtype=np.int64))
        cols.append(np.array(d_cols, dtype=np.int64))
        vals.append(np.array(d_vals, dtype=float))
        r = np.concatenate(rows)
        c_ = np.concatenate(cols)
        v = np.concatenate(vals)
        keep_od = r != c_
        q = sp.coo_matrix((v[keep_od], (r[keep_od], c_[keep_od])), shape=(n_tot, n_tot)).tocsr()
        q = sp.csr_matrix(q - sp.diags(np.asarray(q.sum(axis=1)).ravel()))
        # initial distribution (PASTA: field state at onset is stationary)
        p0 = np.zeros(n_tot)
        init = [sm.instant(sm.initial(), c) for c in range(4)]
        for c in range(4):
            b_in = np.nonzero(cls == c)[0]
            if b_in.size:
                np.add.at(p0, gindex(init[c], b_in), base.pi[b_in])
        # functionals and masks
        is_down = np.zeros(n_tot, dtype=bool)
        is_down[off_down:] = True
        is_reg = np.zeros(n_tot, dtype=bool)
        is_reg[off_down + sm.down_index[REG]] = True
        is_lost = np.zeros(n_tot, dtype=bool)
        is_lost[off_down + sm.down_index[LOST]] = True
        is_pre = ~is_down
        for j, d in enumerate(sm.down):
            if sm.is_pre(d):
                is_pre[off_down + j] = True
        f_op = (is_down & ~is_lost & ~is_pre).astype(float)
        f_reg = is_reg.astype(float)
        # restrict to states reachable from the initial distribution
        q, p0, keep = prune_unreachable(q, p0)
        is_reg, is_lost, is_pre = is_reg[keep], is_lost[keep], is_pre[keep]
        funcs = np.vstack([f_op[keep], f_reg[keep]])
        t_insp = self.ov.inspection_h if anomaly.persistent else math.inf
        exact_inspection = anomaly.persistent and math.isfinite(t_insp) and t_insp > 0
        vt = np.array([t_insp]) if exact_inspection else None
        vals_t, lam, n_terms, w_full = transient_functionals(q, p0, self.t_grid, funcs, self.tol, vt)
        f_op_t, f_reg_t = vals_t[0], vals_t[1]
        # absorption and means from one LU on the transient states (all but REG and LOST)
        trans = np.nonzero(~is_lost & ~is_reg)[0]
        q_tt = sp.csr_matrix(q[trans][:, trans])
        r_reg = np.asarray(q[trans][:, np.nonzero(is_reg)[0]].sum(axis=1)).ravel()
        lu = spla.splu(sp.csc_matrix(-q_tt))
        p0_t = p0[trans]
        g = np.asarray(lu.solve(p0_t, trans="T"), dtype=float).ravel()
        h = np.clip(np.asarray(lu.solve(r_reg), dtype=float).ravel(), 0.0, 1.0)
        p_reg = float(p0_t @ h) + float(p0[is_reg].sum())
        p_op_total = p_reg  # reaching REG requires operator awareness; LOST never does
        pre_t = is_pre[trans]
        if exact_inspection:
            # inspection as an independent uniform residual: survival functions multiply
            s_u = np.clip(1.0 - self.t_grid / t_insp, 0.0, 1.0)
            f_op_t = 1.0 - (1.0 - f_op_t) * s_u
            f_reg_t = 1.0 - (1.0 - f_reg_t) * s_u
            w_t = w_full[0][trans]
            mean_reg = truncated_mean(lu, p0_t, w_t, np.ones(len(trans)), t_insp)
            mean_op = truncated_mean(lu, p0_t, w_t, pre_t, t_insp)
        else:
            mean_reg = float(g @ h) / p_reg if p_reg > 0 else math.inf
            mean_op = float(g[pre_t] @ h[pre_t]) / p_op_total if p_op_total > 0 else math.inf
        p_missed = max(0.0, 1.0 - p_op_total)
        f_auto, p_auto, mean_auto = self._auto_action(anomaly)
        sens = self.sensor_up(anomaly.sensors, anomaly.instrument_observable)
        live = rec_up & tel_up
        return AwarenessResult(
            t_grid=self.t_grid,
            f_auto=f_auto,
            f_op=f_op_t,
            f_reg=f_reg_t,
            p_missed=p_missed,
            p_auto_eventual=p_auto,
            mean_auto_h=mean_auto,
            mean_op_h=mean_op,
            mean_reg_h=mean_reg,
            unobserved_fraction=float(1.0 - base.pi @ live),
            sensor_unavailability=float(1.0 - base.pi @ sens),
            live_path_unavailability=float(1.0 - base.pi @ live),
            n_states=n_tot,
            uniform_rate=lam,
            n_terms=n_terms,
        )

    def _inspection_only(self, anomaly: AnomalyParams) -> AwarenessResult:
        """Persistent anomaly that no instrument records: awareness at the next inspection.

        The residual time to the next inspection of a schedule with random phase is
        Uniform(0, T): F(t) = min(t / T, 1), mean T / 2, 95th percentile 0.95 T.
        """
        t_i = self.ov.inspection_h
        zeros = np.zeros_like(self.t_grid)
        if not math.isfinite(t_i) or t_i <= 0:
            f = zeros
            mean = math.inf
        else:
            f = np.clip(self.t_grid / t_i, 0.0, 1.0)
            mean = t_i / 2.0
        return AwarenessResult(
            t_grid=self.t_grid,
            f_auto=zeros,
            f_op=f,
            f_reg=f,
            p_missed=0.0,
            p_auto_eventual=0.0,
            mean_auto_h=math.inf,
            mean_op_h=mean,
            mean_reg_h=mean,
            unobserved_fraction=1.0,
            sensor_unavailability=1.0,
            live_path_unavailability=1.0,
            n_states=1,
            uniform_rate=0.0,
            n_terms=0,
        )

    def _auto_action(self, anomaly: AnomalyParams) -> tuple[np.ndarray, float, float]:
        """First passage to (sensor up and power up) while the signal is present."""
        base = self.base
        nb = base.n
        auto = self.auto_up(anomaly.sensors, anomaly.instrument_observable)
        if anomaly.persistent:
            k = 1
            sig_rate = 0.0
        else:
            k = self.ov.duration_phases
            assert anomaly.duration_h is not None
            sig_rate = k / anomaly.duration_h
        n_tot = nb * k + 2
        auto_state, miss_state = nb * k, nb * k + 1
        coo = sp.coo_matrix(base.q)
        off = coo.row != coo.col
        br, bc, bv = coo.row[off], coo.col[off], coo.data[off]
        ph = np.arange(k)
        rows = [(br[:, None] * k + ph[None, :]).ravel()]
        cols_arr = np.where(auto[bc][:, None], auto_state, bc[:, None] * k + ph[None, :])
        cols = [cols_arr.ravel()]
        vals = [np.repeat(bv, k)]
        if sig_rate > 0:
            nonauto = np.nonzero(~auto)[0]
            for p in range(k):
                rows.append(nonauto * k + p)
                if p < k - 1:
                    cols.append(nonauto * k + p + 1)
                else:
                    cols.append(np.full(nonauto.size, miss_state))
                vals.append(np.full(nonauto.size, sig_rate))
        r = np.concatenate(rows)
        c_ = np.concatenate(cols)
        v = np.concatenate(vals)
        keep = r != c_
        q = sp.coo_matrix((v[keep], (r[keep], c_[keep])), shape=(n_tot, n_tot)).tocsr()
        q = sp.csr_matrix(q - sp.diags(np.asarray(q.sum(axis=1)).ravel()))
        p0 = np.zeros(n_tot)
        p0[auto_state] = float(base.pi[auto].sum())
        p0[np.nonzero(~auto)[0] * k] = base.pi[~auto]
        f = np.zeros(n_tot)
        f[auto_state] = 1.0
        vals_t, _, _, _ = transient_functionals(q, p0, self.t_grid, f[None, :], self.tol)
        trans = np.arange(nb * k)
        q_tt = sp.csr_matrix(q[trans][:, trans])
        r_auto = np.asarray(q[trans][:, [auto_state]].todense()).ravel()
        _, _, p_abs, mean_abs = absorption_quantities(q_tt, r_auto, p0[trans])
        p_auto = p_abs + p0[auto_state]
        mean_auto = mean_abs / p_auto if p_auto > 0 else math.inf
        return vals_t[0], float(p_auto), float(mean_auto)
