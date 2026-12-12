# Mathematical specification of the model

This document specifies the model implemented in `src/remotemon`. Notation follows
Section 1.B of the project manual. All times are in hours.

## 1. System structure

The chain comprises an access-state environment and five blocks:

| Block | Units | Repair | Notes |
|---|---|---|---|
| `dpg` downhole gauge(s) | 1 or 2 | workover (site visit, long fix time) | beta-factor common cause for two units |
| `spt` surface transmitters | 1 or 2 | site visit | beta-factor common cause for two units |
| `logger` data logger / buffer | 1 | site visit | buffer of B hours for store-and-forward |
| `power` supply | grid (1) or hybrid (2 trains) | utility restoration (grid) or site visit (hybrid) | hybrid trains with common cause |
| `tel` telemetry | 1 or 2 paths | carrier outages self-restore; equipment failures need a site visit | common cause for equipment failures |

Each unit fails at a constant rate λ (exponential hazard; the simulator also allows a
Weibull hazard with the same mean). A block with n identical units has states
(d, φ): d units down (0 ≤ d ≤ n) and φ the Erlang phase of the repair job in progress.
With beta-factor common cause, from d = 0 the independent-failure rate is n(1−β)λ and
the common-cause rate is βλ (all units fail); from d = 1 the remaining unit fails at rate
λ. One visit restores every failed unit of the block.

## 2. Repair logistics

A site-visit repair has time T_rep = T_detect + T_mobilize + T_access(s) + T_fix,
where s is the access state. The access state follows a continuous-time Markov chain
with cyclic states (open → closed → open …) and exponential sojourns. In the exact
evaluator the repair job completes at rate μ(s) = 1/T_rep(s) while the site is
accessible and pauses (rate 0) while it is not; this is a Markov-modulated
(phase-type) repair. The simulator accumulates "work" at rate μ(s) until the sampled
work requirement is met (exponential work for the Markov verification mode, unit work
with lognormal T_fix for the general mode). No Alaska-specific logistics value is
assumed; all access scenarios are hypothetical and named `scenario_hypothetical_*`.

## 3. Anomaly process and detection logic

Anomalies of a type a arrive as a Poisson process; by the PASTA property the field
state at onset is distributed as the stationary distribution π of the base chain. An
anomaly is observable by a set of sensor blocks S_a (for example `{spt, dpg}` for an
injection-pressure excursion, `{spt}` for a loss of annulus pressure, `{dpg}` for a
monitoring-zone pressure change). A persistent anomaly lasts until it is acted upon; a
transient anomaly has a signal of duration D (Erlang-k in the exact evaluator,
deterministic in the simulator).

Indicators of the base state:

* `rec_up` = (any sensor in S_a up) ∧ logger up ∧ power up (the anomaly is being recorded);
* `tel_up` = at least one telemetry path up;
* `auto_up` = (any sensor in S_a up) ∧ power up (automatic protective action is possible).

Stage of the observation process (`markov.Stage`):

1. **Recording.** The record exists once `rec_up` holds while the signal is present.
   A transient anomaly whose signal ends before this is *missed* (absorbing state).
2. **Forwarding.** The record reaches the control room immediately when telemetry is
   up and the anomaly is being recorded live, or when telemetry is restored while the
   store-and-forward buffer still holds the record (buffer timer Erlang-k_B with mean
   B; B = 0 means no buffering). A record that overflowed the buffer is forwarded only
   if the anomaly is still being recorded live when telemetry returns; otherwise it
   remains an on-site archive visible to an inspection.
3. **Operator awareness.** Alarm handling delay Erlang-k_A with mean τ_A; with
   probability p_miss the alarm is missed and the anomaly is found at the next operator
   data review (period R_op).
4. **Regulator awareness** is the earliest of (i) the operator's report: with
   probability p_c within the 24-hour requirement (Erlang-k_R, mean τ_R), otherwise in
   the next semi-annual report (period P_semi); (ii) direct data access: real-time
   portal reviewed with period R_reg, or periodic submission with period P_sub followed
   by a review delay τ_rv, or none; (iii) an inspection (period I), which reveals a
   persistent anomaly whether or not instruments recorded it, and a transient anomaly
   only if an archive exists.

Periodic schedules have a phase that is uniformly random relative to the anomaly, so
the residual time to the next scheduled event is Uniform(0, T). The exact evaluator
represents that residual by a phase-type clock: an equal-weight mixture of
Erlang(j, (k+1)/T), j = 1..k, realized as a Coxian chain of k phases with a single entry
state (`oversight.Clock`); its mean is exactly T/2 and its distribution function differs
from the uniform by at most about 1/sqrt(2 pi k) near t = T (`schedule_phases`, 64 in
the main configuration; `inspection_phases`, 8, for the inspection clock of transient
anomalies, which starts when a record is created). The inspection of a persistent
anomaly is independent of the rest of the chain and is applied exactly: the survival
functions multiply by (1 − t/I)^+ and the means use the truncated-mean identity
E[min(X, U)] = p0·y − (p0 − w)·z / I with y = (−A)^{-1} 1, z = (−A)^{-1} y and w the
state distribution at time I. The simulator has two schedule modes: `timers:
deterministic` uses the schedules themselves with a random phase (so the residual is
exactly uniform); `timers: phase_type` draws the evaluator's mixture, which is the
setting of the CTMC–DES verification (the inspection of a persistent anomaly stays
deterministic in both modes, matching the exact treatment).

## 4. Exact analysis

The base generator is Q_base = ⊕_e (⊕_b Q_b(e)) + Q_env ⊗ I, assembled with Kronecker
sums per environment state. The stationary distribution solves πQ = 0, Σπ = 1.

The awareness chain has states (x, s) with x a base state and s an upstream stage (the
record has not yet reached the control room); every downstream stage (alarm handling,
operator review clock, report phases, semi-annual clock, regulator access clock) is
lumped over x because nothing after forwarding depends on the field state. Instantaneous consequences of a base transition (a record
is created, a record is forwarded, an alarm starts) are applied to the stage when the
transition is assembled, so the chain stays a CTMC. The first-passage distribution to
the aware sets is phase-type, F(t) = 1 − α exp(Tt) 1, evaluated by uniformization
(`markov.transient_functionals`) with Poisson weights to a truncation that keeps the
neglected mass below the configured tolerance; the Poisson weights are computed in a
numerically stable form. Means and absorption probabilities use a sparse LU solve of
(−T) x = b: with g = α(−T)^{-1} (expected sojourn times) and h = (−T)^{-1} r
(absorption probabilities), E[T_aware; aware] = Σ g_i h_i.

Unreachable states are pruned before the computation. The size of the chain and the
number of uniformization terms are recorded in every result.

## 5. Simulation

`des.simulate_trajectory` samples a long trajectory of the environment and of every
block (general repair distributions, Weibull hazards, generation counters to discard
stale events). `des.Observer` places anomalies at uniform onset times after a warm-up
period and applies exactly the semantics of Section 3. Independent trajectories are
seeded with `SeedSequence.spawn`, so results do not depend on the number of workers,
and batch means over trajectories give the standard errors.

## 6. Automatic shut-off

PFD_avg for low-demand operation: 1oo1: λ_DU T/2 + p; 1oo2 with common cause:
((1−β)λ_DU T)²/3 + βλ_DU T/2 + (1−β)p² + βp, where p is the per-demand failure
probability of the logic and final element. `sis.simulate_pfd` checks the formulas by
simulating hidden failures restored at proof tests with random demands.

## 7. Metrics

For each architecture, anomaly type and scenario: P(operator aware within 1 h, 24 h,
7 d); P(regulator aware within 24 h, 30 d, 6 months); mean and 95th-percentile
latencies conditional on eventual awareness; fraction of time the live data path
(record and telemetry) is unavailable; probability that an event requiring 24-hour
reporting is not known to the operator within 24 h; probability that a transient
anomaly is never recorded; probability of automatic protective action at onset,
availability × (1 − PFD).

## 8. Sensitivity

Saltelli sampling (SALib) over independent inputs with log-uniform or uniform
distributions; Jansen estimators of first-order and total indices by parameter group
(design; operator alarm handling and reporting; regulator data access, review and
inspection; environment; component), with bootstrap confidence intervals. The model
evaluated is the exact Markov evaluator with 16-phase schedule clocks and a
single-phase buffer delay (E6 configuration).
