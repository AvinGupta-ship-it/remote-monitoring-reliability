"""Shared helpers for the experiment modules."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from remotemon.architecture import ChainModel, build_chain
from remotemon.config import AccessScenarioSpec, RootConfig
from remotemon.des import SimulationResult, simulate_awareness
from remotemon.markov import AwarenessResult, MarkovEvaluator
from remotemon.metrics import headline_from_exact, headline_from_simulation
from remotemon.oversight import AnomalyParams, OversightParams
from remotemon.provenance import sha256_of_text, transcribed_checksums, write_sidecar


@dataclass
class Context:
    """Run context: configuration, seeds, output locations."""

    cfg: RootConfig
    root: Path
    out_dir: Path
    config_hash: str
    seed_seq: np.random.SeedSequence

    @staticmethod
    def create(cfg: RootConfig, root: Path, config_text: str) -> Context:
        out = root / cfg.results_dir
        (out / "experiments").mkdir(parents=True, exist_ok=True)
        (out / "tables").mkdir(parents=True, exist_ok=True)
        (out / "summary").mkdir(parents=True, exist_ok=True)
        (out / "figures").mkdir(parents=True, exist_ok=True)
        return Context(cfg, root, out, sha256_of_text(config_text), np.random.SeedSequence(cfg.seed))

    def chain(self, arch_id: str, scenario_id: str, **kw: Any) -> ChainModel:
        return build_chain(
            arch_id,
            self.cfg.architectures[arch_id],
            self.cfg.components,
            self.cfg.access_scenarios[scenario_id],
            **kw,
        )

    def chain_for_scenario(self, arch_id: str, scenario: AccessScenarioSpec) -> ChainModel:
        return build_chain(arch_id, self.cfg.architectures[arch_id], self.cfg.components, scenario)

    def oversight(self, chain: ChainModel) -> OversightParams:
        return OversightParams.from_spec(self.cfg.oversight, chain.buffer_h)

    def evaluator(self, chain: ChainModel, ov: OversightParams | None = None) -> MarkovEvaluator:
        n = self.cfg.numerics
        return MarkovEvaluator(
            chain,
            ov or self.oversight(chain),
            t_max=n.t_max,
            grid_points=n.grid_points,
            t_min=n.t_min,
            tol=n.uniformization_tol,
        )

    def anomaly(self, name: str) -> AnomalyParams:
        return AnomalyParams.from_spec(name, self.cfg.anomalies[name])

    def simulate(
        self,
        chain: ChainModel,
        ov: OversightParams,
        anomaly: AnomalyParams,
        t_grid: np.ndarray,
        des: Any,
        seed_seq: np.random.SeedSequence,
    ) -> SimulationResult:
        return simulate_awareness(
            chain,
            ov,
            anomaly,
            t_grid,
            seed_seq,
            des.trajectories,
            des.horizon,
            des.warmup,
            des.anomalies_per_trajectory,
            des.timers,
            des.repairs,
        )

    def write(self, name: str, payload: dict[str, Any], extra: dict[str, Any] | None = None) -> Path:
        path = self.out_dir / "experiments" / f"{name}.json"
        path.write_text(json.dumps(payload, indent=1, default=_json_default))
        write_sidecar(path, self.config_hash, self.cfg.seed, transcribed_checksums(self.root), extra)
        return path


def _json_default(o: Any) -> Any:
    if isinstance(o, np.ndarray):
        return [None if (isinstance(x, float) and not math.isfinite(x)) else x for x in o.tolist()]
    if isinstance(o, np.floating | np.integer):
        v = o.item()
        return None if isinstance(v, float) and not math.isfinite(v) else v
    if isinstance(o, float) and not math.isfinite(o):
        return None
    raise TypeError(f"cannot serialise {type(o)}")


def finite(x: float) -> float | None:
    return x if math.isfinite(x) else None


def exact_payload(r: AwarenessResult, pfd: float = 0.0, with_curves: bool = True) -> dict[str, Any]:
    d: dict[str, Any] = {"metrics": {k: finite(v) for k, v in headline_from_exact(r, pfd).as_dict().items()}}
    d["n_states"] = r.n_states
    d["uniform_rate"] = r.uniform_rate
    d["n_terms"] = r.n_terms
    d["p_auto_eventual"] = r.p_auto_eventual
    if with_curves:
        d["t_grid"] = r.t_grid
        d["f_op"] = r.f_op
        d["f_reg"] = r.f_reg
        d["f_auto"] = r.f_auto
    return d


def des_payload(s: SimulationResult, with_curves: bool = True) -> dict[str, Any]:
    d: dict[str, Any] = {
        "metrics": {k: finite(v) for k, v in headline_from_simulation(s).as_dict().items()},
        "se": {
            "p_op_24h": s.se_at("op", 24.0),
            "p_op_7d": s.se_at("op", 168.0),
            "p_reg_24h": s.se_at("reg", 24.0),
            "p_reg_30d": s.se_at("reg", 720.0),
            "mean_op_h": finite(s.se_mean_op_h),
            "mean_reg_h": finite(s.se_mean_reg_h),
            "p_missed_detection": s.se_p_missed,
        },
        "n_anomalies": s.n_anomalies,
        "n_trajectories": s.n_trajectories,
    }
    if with_curves:
        d["t_grid"] = s.t_grid
        d["f_op"] = s.f_op
        d["f_reg"] = s.f_reg
        d["se_f_op"] = s.se_f_op
        d["se_f_reg"] = s.se_f_reg
    return d


def convergence_table(s: SimulationResult, t_h: float) -> dict[str, list[float]]:
    """Standard error of F_op(t) and F_reg(t) versus the number of trajectories used."""
    j = int(np.argmin(np.abs(s.t_grid - t_h)))
    fo = s.per_batch_f_op[:, j]
    fr = s.per_batch_f_reg[:, j]
    ns = [n for n in (2, 4, 8, 16, 32, 64, 128) if n <= len(fo)]
    if len(fo) not in ns:
        ns.append(len(fo))
    out: dict[str, list[float]] = {
        "n_trajectories": [],
        "se_f_op": [],
        "se_f_reg": [],
        "f_op": [],
        "f_reg": [],
    }
    for n in ns:
        out["n_trajectories"].append(float(n))
        out["se_f_op"].append(float(fo[:n].std(ddof=1) / math.sqrt(n)))
        out["se_f_reg"].append(float(fr[:n].std(ddof=1) / math.sqrt(n)))
        out["f_op"].append(float(fo[:n].mean()))
        out["f_reg"].append(float(fr[:n].mean()))
    return out
