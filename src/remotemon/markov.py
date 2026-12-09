"""Exact analysis of the monitoring-to-oversight chain as a continuous-time Markov chain.

The base chain is the product of the access-state process and the component blocks
(Section 1.B.4). The awareness chain augments each base state with the stage of the
anomaly-observation process; the states in which the operator is aware are lumped
because the remaining regulator-awareness timers do not depend on the field state.
Transient probabilities are computed by uniformization; means and absorption
probabilities by sparse linear solves.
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
from remotemon.oversight import AnomalyParams, OversightParams, delay_rate, periodic_rate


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
    # indicator arrays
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
    """Stage of the anomaly-observation process before the operator is aware.

    sig: remaining Erlang phases of the anomaly signal (-1 persistent, 0 ended)
    rec: 1 once the anomaly has been recorded at the site
    fwd: 1 once the record has reached the operator control room
    buf: consumed buffer phases while a record waits for telemetry (k_B = overflowed)
    op: 0 no alarm; 1..k_A alarm-handling phase; k_A+1 waiting for operator review
    sub: 1 once the data were submitted to the regulator (periodic access mode)
    lost: 1 if a transient anomaly ended without being recorded (absorbing)
    """

    sig: int
    rec: int
    fwd: int
    buf: int
    op: int
    sub: int
    lost: int


class StageMachine:
    """Symbolic transition structure of the stage process given the base-state class.

    Class c = 2 * rec_up + tel_up, where rec_up means the relevant sensor, the logger and
    the power supply are up and tel_up means at least one telemetry path is up.
    """

    def __init__(self, anomaly: AnomalyParams, ov: OversightParams) -> None:
        self.anomaly = anomaly
        self.ov = ov
        self.k_b = ov.buffer_phases if (math.isfinite(ov.buffer_h) and ov.buffer_h > 0) else 1
        self.k_a = ov.alarm_phases
        self.k_d = ov.duration_phases
        self.k_r = ov.report_phases
        self.persistent = anomaly.persistent
        self.buffer_rate = 0.0
        if math.isfinite(ov.buffer_h) and ov.buffer_h > 0:
            self.buffer_rate = self.k_b / ov.buffer_h
        self.sig_rate = 0.0
        if not anomaly.persistent:
            assert anomaly.duration_h is not None
            self.sig_rate = self.k_d / anomaly.duration_h
        self.alarm_rate = self.k_a / ov.alarm_ack_h if ov.alarm_ack_h > 0 else math.inf
        self.review_rate = periodic_rate(ov.operator_review_h)
        self.insp_rate = periodic_rate(ov.inspection_h)
        self.direct_rate = periodic_rate(ov.regulator_review_h) if ov.access_mode == "realtime" else 0.0
        self.sub_rate = periodic_rate(ov.submission_period_h) if ov.access_mode == "periodic" else 0.0
        self.sub_review_rate = delay_rate(ov.submission_review_h) if ov.access_mode == "periodic" else 0.0
        self.report_rate = self.k_r / ov.report_delay_h if ov.report_delay_h > 0 else math.inf
        self.semi_rate = periodic_rate(ov.semiannual_h)
        self.pre: list[Stage] = []
        self.pre_index: dict[Stage, int] = {}
        self.post: list[tuple[str, int, int]] = []  # (kind, phase, sub); kind in cmp/semi/reg
        self.post_index: dict[tuple[str, int, int], int] = {}
        self._enumerate()

    # ------------------------------------------------------------------ helpers
    def initial(self) -> Stage:
        sig = -1 if self.persistent else self.k_d
        return Stage(sig=sig, rec=0, fwd=0, buf=0, op=0, sub=0, lost=0)

    def instant(self, s: Stage, c: int) -> Stage:
        """Apply instantaneous consequences of the base-state class to a stage."""
        rec_up = bool(c >> 1)
        tel_up = bool(c & 1)
        if s.lost or s.fwd:
            return s
        sig_on = s.sig != 0
        rec: int = s.rec
        fwd: int = s.fwd
        buf: int = s.buf
        if sig_on and rec_up:
            rec = 1
        if tel_up and rec:
            live = sig_on and rec_up
            if live or buf < self.k_b:
                fwd = 1
        if rec and not fwd and not tel_up and buf == 0 and self.ov.buffer_h == 0:
            buf = self.k_b
        if fwd:
            op = 1 if s.op == 0 else s.op
            return Stage(sig=0, rec=1, fwd=1, buf=0, op=op, sub=s.sub, lost=0)
        if not sig_on and not rec:
            return Stage(sig=0, rec=0, fwd=0, buf=0, op=0, sub=0, lost=1)
        return Stage(sig=s.sig, rec=rec, fwd=0, buf=buf, op=0, sub=0, lost=0)

    def _evidence(self, s: Stage) -> bool:
        return bool(s.rec) or self.persistent

    def transitions(self, s: Stage, c: int) -> list[tuple[str, Stage | tuple[str, int, int], float]]:
        """Stage transitions (kind, target, rate) from pre-op stage ``s`` under class ``c``."""
        out: list[tuple[str, Stage | tuple[str, int, int], float]] = []
        if s.lost:
            return out
        tel_up = bool(c & 1)
        if self.insp_rate > 0 and self._evidence(s):
            out.append(("post", ("reg", 0, 0), self.insp_rate))
        if s.fwd == 0:
            if s.sig > 0 and self.sig_rate > 0:
                out.append(("pre", self.instant(s._replace(sig=s.sig - 1), c), self.sig_rate))
            if s.rec and s.buf < self.k_b and not tel_up and self.buffer_rate > 0:
                out.append(("pre", self.instant(s._replace(buf=s.buf + 1), c), self.buffer_rate))
            return out
        # forwarded: alarm handling, operator review, direct regulator access
        if 1 <= s.op <= self.k_a:
            if s.op < self.k_a:
                out.append(("pre", s._replace(op=s.op + 1), self.alarm_rate))
            else:
                p_m = self.ov.p_missed_alarm
                if p_m < 1.0:
                    out.extend(self._aware_entries(s.sub, self.alarm_rate * (1.0 - p_m)))
                if p_m > 0.0:
                    out.append(("pre", s._replace(op=self.k_a + 1), self.alarm_rate * p_m))
        elif s.op == self.k_a + 1 and self.review_rate > 0:
            out.extend(self._aware_entries(s.sub, self.review_rate))
        if self.direct_rate > 0:
            out.append(("post", ("reg", 0, 0), self.direct_rate))
        if self.sub_rate > 0 and s.sub == 0:
            out.append(("pre", s._replace(sub=1), self.sub_rate))
        if self.sub_review_rate > 0 and s.sub == 1:
            out.append(("post", ("reg", 0, 0), self.sub_review_rate))
        return out

    def _aware_entries(self, sub: int, rate: float) -> list[tuple[str, Stage | tuple[str, int, int], float]]:
        p_c = self.ov.report_compliance
        out: list[tuple[str, Stage | tuple[str, int, int], float]] = []
        if p_c > 0:
            out.append(("post", ("cmp", 1, sub), rate * p_c))
        if p_c < 1:
            out.append(("post", ("semi", 0, sub), rate * (1.0 - p_c)))
        return out

    def post_transitions(self, st: tuple[str, int, int]) -> list[tuple[tuple[str, int, int], float]]:
        kind, ph, sub = st
        out: list[tuple[tuple[str, int, int], float]] = []
        if kind == "reg":
            return out
        if kind == "cmp":
            if ph < self.k_r:
                out.append((("cmp", ph + 1, sub), self.report_rate))
            else:
                out.append((("reg", 0, 0), self.report_rate))
        elif self.semi_rate > 0:
            out.append((("reg", 0, 0), self.semi_rate))
        if self.insp_rate > 0:
            out.append((("reg", 0, 0), self.insp_rate))
        if self.direct_rate > 0:
            out.append((("reg", 0, 0), self.direct_rate))
        if self.sub_rate > 0 and sub == 0:
            out.append(((kind, ph, 1), self.sub_rate))
        if self.sub_review_rate > 0 and sub == 1:
            out.append((("reg", 0, 0), self.sub_review_rate))
        return out

    def _enumerate(self) -> None:
        start = [self.instant(self.initial(), c) for c in range(4)]
        frontier = list(dict.fromkeys(start))
        for s in frontier:
            self.pre_index[s] = len(self.pre)
            self.pre.append(s)
        post_frontier: list[tuple[str, int, int]] = []
        while frontier:
            s = frontier.pop()
            for c in range(4):
                t = self.instant(s, c)
                if t not in self.pre_index:
                    self.pre_index[t] = len(self.pre)
                    self.pre.append(t)
                    frontier.append(t)
                for _kind, tgt, _rate in self.transitions(s, c):
                    if isinstance(tgt, Stage):
                        if tgt not in self.pre_index:
                            self.pre_index[tgt] = len(self.pre)
                            self.pre.append(tgt)
                            frontier.append(tgt)
                    elif tgt not in self.post_index:
                        self.post_index[tgt] = len(self.post)
                        self.post.append(tgt)
                        post_frontier.append(tgt)
        while post_frontier:
            p = post_frontier.pop()
            for tgt, _ in self.post_transitions(p):
                if tgt not in self.post_index:
                    self.post_index[tgt] = len(self.post)
                    self.post.append(tgt)
                    post_frontier.append(tgt)
        if ("reg", 0, 0) not in self.post_index:
            self.post_index[("reg", 0, 0)] = len(self.post)
            self.post.append(("reg", 0, 0))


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
) -> tuple[np.ndarray, float, int]:
    """Compute sum_i f_k[i] p_i(t) for each t by uniformization.

    ``functionals`` has shape (n_functionals, n_states). Returns an array of shape
    (n_functionals, len(t_grid)), the uniformization rate and the number of terms.
    """
    n = q.shape[0]
    diag = -q.diagonal()
    lam = float(diag.max()) * 1.0000001 if n > 0 else 0.0
    if lam <= 0:
        vals = functionals @ p0
        return np.tile(vals[:, None], (1, len(t_grid))), 0.0, 1
    pmat = sp.csr_matrix(q / lam + sp.identity(n, format="csr"))
    pmat_t = sp.csr_matrix(pmat.T)
    t_max = float(t_grid.max())
    lt_max = lam * t_max
    n_max = int(lt_max + 12.0 * math.sqrt(lt_max + 1.0) + 30)
    v = p0.copy()
    fvals = np.empty((n_max + 1, functionals.shape[0]))
    fvals[0] = functionals @ v
    for k in range(1, n_max + 1):
        v = pmat_t @ v
        fvals[k] = functionals @ v
    out = np.empty((functionals.shape[0], len(t_grid)))
    ks = np.arange(n_max + 1)
    for j, t in enumerate(t_grid):
        w = poisson.pmf(ks, lam * t)
        out[:, j] = w @ fvals
    return out, lam, n_max + 1


def prune_unreachable(q: sp.csr_matrix, p0: np.ndarray) -> tuple[sp.csr_matrix, np.ndarray, np.ndarray]:
    """Drop states not reachable from the support of ``p0``; returns (q, p0, kept indices)."""
    from scipy.sparse.csgraph import breadth_first_order

    start = np.nonzero(p0 > 0)[0]
    if start.size == 0:
        return q, p0, np.arange(q.shape[0])
    n = q.shape[0]
    adj = sp.csr_matrix(q)
    adj.data = np.ones_like(adj.data)
    # add a virtual root connected to every start state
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
    a = sp.csc_matrix(-q_trans)
    lu = spla.splu(a)
    g = np.asarray(lu.solve(p0, trans="T"), dtype=float).ravel()
    h = np.clip(np.asarray(lu.solve(r_target), dtype=float).ravel(), 0.0, 1.0)
    p_abs = float(p0 @ h)
    mean_time = float(g @ h)
    return g, h, p_abs, mean_time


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
        sm = StageMachine(anomaly, self.ov)
        base = self.base
        nb = base.n
        rec_up = self.rec_up(anomaly.sensors, anomaly.instrument_observable)
        tel_up = self.tel_up()
        cls = (rec_up.astype(int) << 1) | tel_up.astype(int)
        n_pre = len(sm.pre)
        n_post = len(sm.post)
        n_tot = nb * n_pre + n_post
        # instant table
        t_inst = np.zeros((n_pre, 4), dtype=np.int64)
        for i, s in enumerate(sm.pre):
            for c in range(4):
                t_inst[i, c] = sm.pre_index[sm.instant(s, c)]
        rows: list[np.ndarray] = []
        cols: list[np.ndarray] = []
        vals: list[np.ndarray] = []
        # base transitions carried into every stage
        coo = sp.coo_matrix(base.q)
        off = coo.row != coo.col
        br, bc, bv = coo.row[off], coo.col[off], coo.data[off]
        s_idx = np.arange(n_pre)
        rows.append((br[:, None] * n_pre + s_idx[None, :]).ravel())
        cols.append((bc[:, None] * n_pre + t_inst[s_idx[None, :], cls[bc][:, None]]).ravel())
        vals.append(np.repeat(bv, n_pre))
        # stage transitions by class
        for c in range(4):
            b_in = np.nonzero(cls == c)[0]
            if b_in.size == 0:
                continue
            for i, s in enumerate(sm.pre):
                for _kind, tgt, rate in sm.transitions(s, c):
                    if rate <= 0:
                        continue
                    rows.append(b_in * n_pre + i)
                    if isinstance(tgt, Stage):
                        cols.append(b_in * n_pre + sm.pre_index[tgt])
                    else:
                        cols.append(np.full(b_in.size, nb * n_pre + sm.post_index[tgt]))
                    vals.append(np.full(b_in.size, rate))
        # post transitions
        for j, pst in enumerate(sm.post):
            for tgt, rate in sm.post_transitions(pst):
                rows.append(np.array([nb * n_pre + j]))
                cols.append(np.array([nb * n_pre + sm.post_index[tgt]]))
                vals.append(np.array([rate]))
        r = np.concatenate(rows)
        c_ = np.concatenate(cols)
        v = np.concatenate(vals)
        keep = r != c_
        q = sp.coo_matrix((v[keep], (r[keep], c_[keep])), shape=(n_tot, n_tot)).tocsr()
        q = sp.csr_matrix(q - sp.diags(np.asarray(q.sum(axis=1)).ravel()))
        # initial distribution
        p0 = np.zeros(n_tot)
        init_stage = np.array([sm.pre_index[sm.instant(sm.initial(), c)] for c in range(4)])
        np.add.at(p0, np.arange(nb) * n_pre + init_stage[cls], base.pi)
        # functionals
        pre_lost = np.array([s.lost == 1 for s in sm.pre])
        in_pre = np.zeros(n_tot)
        in_pre[: nb * n_pre] = 1.0
        f_op = 1.0 - in_pre  # mass outside pre states (operator aware)
        f_reg = np.zeros(n_tot)
        f_reg[nb * n_pre + sm.post_index[("reg", 0, 0)]] = 1.0
        funcs = np.vstack([f_op, f_reg])
        # restrict to states reachable from the initial distribution
        q, p0, keep = prune_unreachable(q, p0)
        in_pre = in_pre[keep]
        f_op = f_op[keep]
        f_reg = f_reg[keep]
        funcs = np.vstack([f_op, f_reg])
        vals_t, lam, n_terms = transient_functionals(q, p0, self.t_grid, funcs, self.tol)
        # absorption and means from one solve on the transient states (all but REG and lost)
        lost_mask = np.zeros(n_tot, dtype=bool)
        lost_mask[: nb * n_pre] = np.tile(pre_lost, nb)
        lost_mask = lost_mask[keep]
        reg_state_full = nb * n_pre + sm.post_index[("reg", 0, 0)]
        is_reg = np.zeros(n_tot, dtype=bool)
        is_reg[reg_state_full] = True
        is_reg = is_reg[keep]
        trans = np.nonzero(~lost_mask & ~is_reg)[0]
        q_tt = sp.csr_matrix(q[trans][:, trans])
        reg_cols = np.nonzero(is_reg)[0]
        r_reg = np.asarray(q[trans][:, reg_cols].sum(axis=1)).ravel()
        g, h, p_reg, mean_reg_abs = absorption_quantities(q_tt, r_reg, p0[trans])
        p_reg += float(p0[is_reg].sum())
        mean_reg = mean_reg_abs / p_reg if p_reg > 0 else math.inf
        pre_trans = in_pre[trans].astype(bool)
        p_op_total = p_reg  # reaching REG requires operator awareness; lost states never do
        mean_op_abs = float(g[pre_trans] @ h[pre_trans])
        mean_op = mean_op_abs / p_op_total if p_op_total > 0 else math.inf
        p_missed = max(0.0, 1.0 - p_op_total)
        # automatic protective action: base chain with signal timer
        f_auto, p_auto, mean_auto = self._auto_action(anomaly)
        # unobserved fractions
        sens = self.sensor_up(anomaly.sensors, anomaly.instrument_observable)
        live = rec_up & tel_up
        return AwarenessResult(
            t_grid=self.t_grid,
            f_auto=f_auto,
            f_op=vals_t[0],
            f_reg=vals_t[1],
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
        # states: (base, phase) for phase in 1..k, plus AUTO and MISSED absorbing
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
        vals_t, _, _ = transient_functionals(q, p0, self.t_grid, f[None, :], self.tol)
        trans = np.arange(nb * k)
        q_tt = sp.csr_matrix(q[trans][:, trans])
        r_auto = np.asarray(q[trans][:, [auto_state]].todense()).ravel()
        _, _, p_abs, mean_abs = absorption_quantities(q_tt, r_auto, p0[trans])
        p_auto = p_abs + p0[auto_state]
        mean_auto = mean_abs / p_auto if p_auto > 0 else math.inf
        return vals_t[0], float(p_auto), float(mean_auto)
