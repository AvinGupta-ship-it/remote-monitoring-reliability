"""Grouped variance-based sensitivity analysis (Section 1.B.8, E6).

Saltelli sampling with the Jansen estimators (SALib) on the exact Markov evaluator.
Parameters are grouped as design, operator (alarm handling and reporting), regulator
(data access, review and inspection), environment and component; group indices use
SALib's group support. Bootstrap confidence intervals are reported.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from typing import Any

import numpy as np
from SALib.analyze import sobol as sobol_analyze
from SALib.sample import sobol as sobol_sample

from remotemon.architecture import ParameterOverrides, build_chain
from remotemon.config import AccessScenarioSpec, AccessStateSpec, RootConfig, SobolParameter
from remotemon.markov import MarkovEvaluator
from remotemon.oversight import AnomalyParams, OversightParams

OUTPUT_NAMES: tuple[str, ...] = ("p_op_24h", "p_reg_30d", "mean_op_h", "mean_reg_h")


def problem_definition(params: list[SobolParameter]) -> dict[str, Any]:
    """SALib problem dictionary (sampling in [0, 1]; transformed afterwards)."""
    return {
        "num_vars": len(params),
        "names": [p.name for p in params],
        "bounds": [[0.0, 1.0] for _ in params],
        "groups": [p.group for p in params],
    }


def transform(u: np.ndarray, params: list[SobolParameter]) -> dict[str, float]:
    """Map a unit-cube sample to parameter values (log-uniform or uniform)."""
    out: dict[str, float] = {}
    for j, p in enumerate(params):
        x = float(u[j])
        if p.scale == "log":
            out[p.name] = math.exp(math.log(p.low) + x * (math.log(p.high) - math.log(p.low)))
        else:
            out[p.name] = p.low + x * (p.high - p.low)
    return out


def _scenario_with_closure(base: AccessScenarioSpec, closure_fraction: float) -> AccessScenarioSpec:
    """Two-state scenario with the base closure duration and the given closure fraction."""
    closed = [s for s in base.states if not s.accessible]
    opened = [s for s in base.states if s.accessible]
    if not closed or closure_fraction <= 0:
        st = opened[0]
        return base.model_copy(update={"states": [st.model_copy(update={"mean_sojourn": math.inf})]})
    c = closed[0]
    o = opened[0]
    open_mean = c.mean_sojourn * (1.0 - closure_fraction) / closure_fraction
    return base.model_copy(
        update={
            "states": [
                AccessStateSpec(name=o.name, mean_sojourn=open_mean, access_time=o.access_time, accessible=True),
                AccessStateSpec(
                    name=c.name,
                    mean_sojourn=c.mean_sojourn,
                    access_time=c.access_time,
                    accessible=False,
                ),
            ]
        }
    )


def evaluate_point(cfg: RootConfig, values: dict[str, float], t_max: float = 720.0) -> dict[str, float]:
    """Evaluate the exact model at one parameter point (used by E6)."""
    e6 = cfg.experiments.e6
    arch = cfg.architectures[e6.base_architecture]
    upd: dict[str, Any] = {}
    if "buffer_h" in values:
        upd["buffer_hours"] = values["buffer_h"]
    if "telemetry_paths" in values:
        upd["telemetry_paths"] = 2 if values["telemetry_paths"] >= 0.5 else 1
    if "spt_units" in values:
        upd["spt_units"] = 2 if values["spt_units"] >= 0.5 else 1
    arch = arch.model_copy(update=upd)
    mult = values.get("field_rate_multiplier", 1.0)
    ov_rates = {
        "surface_transmitter": mult,
        "hybrid_power_unit": mult,
    }
    comps = cfg.components
    if "logger_failure_rate" in values:
        ov_rates["data_logger"] = values["logger_failure_rate"] / comps.data_logger.failure_rate
    if "telemetry_equipment_rate" in values:
        ov_rates["telemetry"] = values["telemetry_equipment_rate"] / comps.telemetry.equipment_failure_rate
    overrides = ParameterOverrides(
        rate_multipliers=ov_rates,
        telemetry_outage_mean_h=values.get("telemetry_outage_mean_h"),
        visit_mobilize_h=values.get("visit_mobilize_h"),
        ccf_beta=values.get("ccf_beta"),
        grid_restore_h=values.get("grid_restore_h"),
    )
    scenario = cfg.access_scenarios[e6.access_scenario]
    if "closure_fraction" in values:
        scenario = _scenario_with_closure(scenario, values["closure_fraction"])
    chain = build_chain(e6.base_architecture, arch, comps, scenario, overrides)
    ov = OversightParams.from_spec(cfg.oversight, chain.buffer_h)
    changes: dict[str, object] = {"buffer_phases": e6.buffer_phases, "schedule_phases": e6.schedule_phases}
    if "operator_review_h" in values:
        changes["operator_review_h"] = values["operator_review_h"]
    if "p_missed_alarm" in values:
        changes["p_missed_alarm"] = values["p_missed_alarm"]
    if "report_compliance" in values:
        changes["report_compliance"] = values["report_compliance"]
    if "access_mode" in values:
        changes["access_mode"] = "realtime" if values["access_mode"] >= 0.5 else "periodic"
    if "regulator_review_h" in values:
        changes["regulator_review_h"] = values["regulator_review_h"]
        changes["submission_period_h"] = values["regulator_review_h"]
    if "submission_review_h" in values:
        changes["submission_review_h"] = values["submission_review_h"]
    if "inspection_h" in values:
        changes["inspection_h"] = values["inspection_h"]
    ov = ov.with_(**changes)
    ev = MarkovEvaluator(chain, ov, t_max=t_max, grid_points=12, t_min=1.0)
    r = ev.evaluate(AnomalyParams.from_spec(e6.anomaly, cfg.anomalies[e6.anomaly]))
    return {
        "p_op_24h": r.cdf_at("op", 24.0),
        "p_reg_30d": r.cdf_at("reg", 720.0),
        "mean_op_h": r.mean_op_h,
        "mean_reg_h": r.mean_reg_h,
    }


def _worker(args: tuple[RootConfig, dict[str, float]]) -> dict[str, float]:
    cfg, values = args
    return evaluate_point(cfg, values)


@dataclass
class SobolResult:
    """Sobol indices for every output and parameter / group, with bootstrap intervals."""

    names: list[str]
    groups: list[str]
    outputs: dict[str, dict[str, Any]]
    samples: np.ndarray
    responses: np.ndarray
    n_samples: int
    n_evaluations: int


def run_sobol(
    cfg: RootConfig,
    seed: int,
    evaluator: Callable[[dict[str, float]], dict[str, float]] | None = None,
    workers: int = 0,
) -> SobolResult:
    """Saltelli sampling and Jansen estimation of first-order, total and group indices."""
    e6 = cfg.experiments.e6
    params = e6.parameters
    problem = problem_definition(params)
    u = sobol_sample.sample(problem, e6.n_samples, calc_second_order=False, seed=seed)
    points = [transform(row, params) for row in u]
    if evaluator is not None:
        results = [evaluator(p) for p in points]
    elif workers and workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            results = list(ex.map(_worker, [(cfg, p) for p in points], chunksize=32))
    else:
        results = [evaluate_point(cfg, p) for p in points]
    y = np.array([[r[k] for k in OUTPUT_NAMES] for r in results])
    outputs: dict[str, dict[str, Any]] = {}
    rng = np.random.default_rng(seed)
    for k, name in enumerate(OUTPUT_NAMES):
        col = y[:, k]
        if not np.all(np.isfinite(col)):
            col = np.where(np.isfinite(col), col, np.nanmax(col[np.isfinite(col)]))
        si = sobol_analyze.analyze(
            problem,
            col,
            calc_second_order=False,
            num_resamples=e6.bootstrap,
            conf_level=0.95,
            seed=int(rng.integers(0, 2**31 - 1)),
        )
        group_names = list(dict.fromkeys(problem["groups"]))
        if len(group_names) != len(si["S1"]):
            raise RuntimeError("unexpected number of group indices returned by SALib")
        outputs[name] = {
            "S1": [float(v) for v in si["S1"]],
            "S1_conf": [float(v) for v in si["S1_conf"]],
            "ST": [float(v) for v in si["ST"]],
            "ST_conf": [float(v) for v in si["ST_conf"]],
            "group_names": group_names,
            "variance": float(np.var(col)),
            "mean": float(np.mean(col)),
        }
    return SobolResult(
        names=[p.name for p in params],
        groups=[p.group for p in params],
        outputs=outputs,
        samples=u,
        responses=y,
        n_samples=e6.n_samples,
        n_evaluations=int(u.shape[0]),
    )
