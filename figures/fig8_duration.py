"""Figure 8: missed-detection probability versus anomaly duration (E7)."""

from __future__ import annotations

import matplotlib.pyplot as plt

from common import HYPO, TEXT_WIDTH_IN, arch_label, config_from_argv, load, results_hash, save, setup, style_for


def main() -> None:
    cfg = config_from_argv()
    setup()
    e7 = load(cfg, "e7")
    rows = [r for r in e7["rows"] if r["duration_h"] is not None]
    archs = list(dict.fromkeys(r["architecture"] for r in rows))
    fig, axes = plt.subplots(1, 2, figsize=(TEXT_WIDTH_IN, 3.8))
    for k, aid in enumerate(archs):
        col, ls = style_for(k)
        rs = [r for r in rows if r["architecture"] == aid]
        d = [r["duration_h"] for r in rs]
        axes[0].plot(
            d,
            [r["exact"]["metrics"]["p_missed_detection"] for r in rs],
            color=col,
            ls=ls,
            marker="o",
            ms=3,
            label=arch_label(aid),
        )
        axes[1].plot(
            d,
            [r["exact"]["metrics"]["p_op_24h"] for r in rs],
            color=col,
            ls=ls,
            marker="o",
            ms=3,
            label=arch_label(aid),
        )
        des = [r for r in rs if "des" in r]
        if des:
            axes[0].errorbar(
                [r["duration_h"] for r in des],
                [r["des"]["metrics"]["p_missed_detection"] for r in des],
                yerr=[2 * r["des"]["se"]["p_missed_detection"] for r in des],
                fmt="k_",
                ms=7,
                capsize=2,
                lw=0.8,
                label=f"simulation, {aid} (general distributions)" if k == 0 else None,
            )
    for ax in axes:
        ax.set_xscale("log")
        ax.set_xlabel("anomaly signal duration (h)")
    axes[0].set_yscale("log")
    axes[0].set_yticks([0.004, 0.006, 0.008, 0.01, 0.015, 0.02, 0.03])
    axes[0].set_yticklabels(["0.004", "0.006", "0.008", "0.01", "0.015", "0.02", "0.03"])
    axes[0].set_ylabel("P(anomaly never recorded)")
    axes[1].set_ylabel("P(operator aware within 24 h)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=3, fontsize=8, bbox_to_anchor=(0.5, 0.0))
    fig.get_layout_engine().set(rect=(0, 0.14, 1, 0.86))
    caption = (
        "Figure 8. Transient anomalies (E7): probability that an anomaly observable only by the surface "
        "transmitters is never recorded (left) and probability of operator awareness within 24 h (right) "
        "against the signal duration, by architecture (A1, A2 and A3 coincide in the left panel); exact Markov "
        "evaluation with Erlang-2 signal durations. "
        "Black ticks: simulation with fixed signal durations, lognormal repairs and deterministic schedules "
        "(two standard errors). " + HYPO
    )
    save(fig, cfg, "fig8_duration", {"e7.json": results_hash(cfg, "e7")}, caption)


if __name__ == "__main__":
    main()
