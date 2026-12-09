"""Property tests: latency is monotone non-increasing in added redundancy (Section 1.D)."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from remotemon.architecture import build_chain
from remotemon.markov import MarkovEvaluator
from remotemon.oversight import AnomalyParams, OversightParams


@given(
    st.sampled_from(["spt_units", "telemetry_paths", "dpg_units"]),
    st.sampled_from(["annulus_pressure", "monitoring_zone", "injection_pressure"]),
)
@settings(max_examples=6, deadline=None)
def test_redundancy_does_not_increase_latency(cfg, field: str, anomaly: str) -> None:  # type: ignore[no-untyped-def]
    base = cfg.architectures["A1"]
    more = base.model_copy(update={field: 2})
    scenario = cfg.access_scenarios["scenario_hypothetical_seasonal"]
    a = AnomalyParams.from_spec(anomaly, cfg.anomalies[anomaly])
    vals = []
    for arch in (base, more):
        chain = build_chain("X", arch, cfg.components, scenario)
        ov = OversightParams.from_spec(cfg.oversight, chain.buffer_h)
        ev = MarkovEvaluator(chain, ov, t_max=720.0, grid_points=25)
        r = ev.evaluate(a)
        vals.append((r.cdf_at("op", 24.0), r.mean_op_h))
    assert vals[1][0] >= vals[0][0] - 1e-9
    assert vals[1][1] <= vals[0][1] + 1e-9


def test_buffer_does_not_increase_latency(cfg) -> None:  # type: ignore[no-untyped-def]
    scenario = cfg.access_scenarios["scenario_hypothetical_seasonal"]
    a = AnomalyParams.from_spec("transient_pressure_24h", cfg.anomalies["transient_pressure_24h"])
    prev_mean = None
    for b in (0.0, 24.0, 168.0):
        arch = cfg.architectures["A1"].model_copy(update={"buffer_hours": b})
        chain = build_chain("X", arch, cfg.components, scenario)
        ov = OversightParams.from_spec(cfg.oversight, chain.buffer_h)
        ev = MarkovEvaluator(chain, ov, t_max=720.0, grid_points=25)
        r = ev.evaluate(a)
        if prev_mean is not None:
            assert r.mean_op_h <= prev_mean + 1e-9
        prev_mean = r.mean_op_h
