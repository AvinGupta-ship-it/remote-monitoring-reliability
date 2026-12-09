"""Sensitivity machinery: transforms and a Sobol run on a cheap surrogate."""

from __future__ import annotations

import numpy as np

from remotemon.config import SobolParameter
from remotemon.sensitivity import OUTPUT_NAMES, run_sobol, transform


def test_transform_bounds() -> None:
    params = [
        SobolParameter(name="a", group="design", low=1.0, high=100.0, scale="log"),
        SobolParameter(name="b", group="operation", low=0.0, high=2.0, scale="linear"),
    ]
    v0 = transform(np.array([0.0, 0.0]), params)
    v1 = transform(np.array([1.0, 1.0]), params)
    assert v0 == {"a": 1.0, "b": 0.0}
    assert abs(v1["a"] - 100.0) < 1e-9 and v1["b"] == 2.0


def test_sobol_on_additive_surrogate(cfg) -> None:  # type: ignore[no-untyped-def]
    small = cfg.model_copy(deep=True)
    small.experiments.e6.n_samples = 256
    small.experiments.e6.bootstrap = 20

    def surrogate(v: dict[str, float]) -> dict[str, float]:
        # only the operation group matters in this surrogate
        y = np.log(v["operator_review_h"]) + 0.5 * np.log(v["inspection_h"])
        return dict.fromkeys(OUTPUT_NAMES, float(y))

    res = run_sobol(small, seed=1, evaluator=surrogate)
    out = res.outputs["p_op_24h"]
    idx = out["group_names"].index("operation")
    assert out["ST"][idx] > 0.9
    for j, g in enumerate(out["group_names"]):
        if g != "operation":
            assert abs(out["ST"][j]) < 0.1
