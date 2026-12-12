"""Figure 8: missed-detection probability versus anomaly duration (E7)."""

from __future__ import annotations

from typing import Any

import matplotlib
import matplotlib.pyplot as plt
import numpy as np

from common import (
    HYPO,
    TEXT_WIDTH_IN,
    arch_label,
    arch_style,
    config_from_argv,
    label_panels,
    load,
    results_hash,
    save,
    setup,
)

COINCIDE_TOL = 2e-4


def main() -> None:
    cfg = config_from_argv()
    setup()
    e7 = load(cfg, "e7")
    rows = [r for r in e7["rows"] if r["duration_h"] is not None]
    archs = list(dict.fromkeys(r["architecture"] for r in rows))
    fig, axes = plt.subplots(1, 2, figsize=(TEXT_WIDTH_IN, 3.9))
    missed = {
        a: np.array([r["exact"]["metrics"]["p_missed_detection"] for r in rows if r["architecture"] == a])
        for a in archs
    }
    coincide = [a for a in archs[1:] if np.abs(missed[a] - missed[archs[0]]).max() < COINCIDE_TOL]
    for aid in archs:
        col, ls = arch_style(aid)
        rs = [r for r in rows if r["architecture"] == aid]
        d = [r["duration_h"] for r in rs]
        if aid == archs[0] or aid not in coincide:
            axes[0].plot(d, missed[aid], color=col, ls=ls, marker="o", ms=3, label=arch_label(aid))
        p24 = [r["exact"]["metrics"]["p_op_24h"] for r in rs]
        axes[1].plot(d, p24, color=col, ls=ls, marker="o", ms=3, label=arch_label(aid))
        ver = [r for r in rs if "des_verification" in r]
        if ver:
            axes[0].errorbar(
                [r["duration_h"] for r in ver],
                [r["des_verification"]["metrics"]["p_missed_detection"] for r in ver],
                yerr=[2 * r["des_verification"]["se"]["p_missed_detection"] for r in ver],
                fmt="k_",
                ms=8,
                capsize=2,
                lw=0.8,
                label=f"simulation, {aid}, same distributions (verification)",
            )
            axes[0].errorbar(
                [r["duration_h"] * 1.12 for r in ver],
                [r["des_fixed_duration"]["metrics"]["p_missed_detection"] for r in ver],
                yerr=[2 * r["des_fixed_duration"]["se"]["p_missed_detection"] for r in ver],
                fmt="^",
                color="#777777",
                mfc="white",
                ms=5,
                capsize=2,
                lw=0.8,
                label=f"simulation, {aid}, fixed durations and lognormal repairs (sensitivity)",
            )
    for ax in axes:
        ax.set_xscale("log")
        ax.set_xticks([0.5, 1, 3, 6, 12, 24, 72, 168, 720])
        ax.set_xticklabels(
            ["30 min", "1 h", "3 h", "6 h", "12 h", "1 d", "3 d", "7 d", "30 d"], fontsize=8, rotation=45, ha="right"
        )
        ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
        ax.set_xlabel("anomaly signal duration")
    axes[0].set_yscale("log")
    axes[0].set_yticks([0.004, 0.006, 0.008, 0.01, 0.015, 0.02, 0.03])
    axes[0].set_yticklabels(["0.004", "0.006", "0.008", "0.01", "0.015", "0.02", "0.03"])
    axes[0].set_ylabel("P(anomaly never recorded)")
    axes[1].set_ylabel("P(operator aware within 24 h)")
    label_panels(axes)
    h0, l0 = axes[0].get_legend_handles_labels()
    h1, l1 = axes[1].get_legend_handles_labels()
    seen: dict[str, Any] = {}
    for h, lab in zip(h0 + h1, l0 + l1, strict=True):
        seen.setdefault(lab, h)
    order = sorted(seen, key=lambda lab: (lab.startswith("simulation"), lab))
    fig.legend([seen[k] for k in order], order, loc="lower center", ncol=2, fontsize=8, bbox_to_anchor=(0.5, 0))
    fig.get_layout_engine().set(rect=(0, 0.26, 1, 0.74))
    note = f" ({archs[0]}, {', '.join(coincide)} coincide in (a))" if coincide else ""
    caption = (
        "Figure 8. Transient anomalies (E7) observable only by the surface transmitters. (a) Probability that the "
        f"anomaly is never recorded against the signal duration, by architecture{note}; exact Markov evaluation "
        "with Erlang-2 signal durations. Black ticks: simulation with the evaluator's own distributions (Erlang "
        "durations, exponential repairs, phase-type schedule residuals), the verification; open gray triangles: "
        "simulation with fixed signal durations, lognormal repairs and deterministic schedules, a sensitivity "
        "check (both two standard errors, offset horizontally). (b) Probability of operator awareness within 24 hours "
        "against the signal duration. " + HYPO
    )
    save(fig, cfg, "fig8_duration", {"e7.json": results_hash(cfg, "e7")}, caption)


if __name__ == "__main__":
    main()
