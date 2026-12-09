"""Figure 2: CTMC versus DES verification on Markovian configurations (E1)."""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np

from common import HYPO, config_from_argv, hours_axis, load, results_hash, save, setup, style_for


def main() -> None:
    cfg = config_from_argv()
    setup()
    e1 = load(cfg, "e1")
    ver = e1["verification"]
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.0))
    for k, v in enumerate(ver):
        col, ls = style_for(k)
        t = np.array(v["exact"]["t_grid"], dtype=float)
        label = f"{v['architecture']}, {v['anomaly'].replace('_', ' ')}"
        for ax, key, sek in ((axes[0], "f_op", "se_f_op"), (axes[1], "f_reg", "se_f_reg")):
            fe = np.array(v["exact"][key], dtype=float)
            fd = np.array(v["des"][key], dtype=float)
            se = np.array(v["des"][sek], dtype=float)
            m = t > 0
            ax.plot(t[m], fe[m], color=col, ls=ls, lw=1.6, label=f"exact: {label}")
            ax.errorbar(
                t[m][::12],
                fd[m][::12],
                yerr=2 * se[m][::12],
                fmt="o",
                ms=3,
                color=col,
                capsize=2,
                lw=0.8,
                label=f"simulation: {label}",
            )
    for ax, ttl in zip(axes, ("Operator awareness", "Regulator awareness"), strict=True):
        hours_axis(ax)
        ax.set_ylim(0, 1.02)
        ax.set_xlabel("time after anomaly onset")
        ax.set_title(ttl)
    axes[0].set_ylabel("cumulative probability of awareness")
    axes[1].legend(fontsize=6, loc="lower right")
    maxz = max(max(v["max_z_op"], v["max_z_reg"]) for v in ver)
    caption = (
        "Figure 2. Verification of the discrete-event simulator against the exact continuous-time Markov chain "
        "on configurations with exponential repairs and timers (E1). Lines: exact first-passage distributions; "
        "points: simulation estimates with two-standard-error bars from independent trajectories. "
        f"Largest standardised difference on the grid: {maxz:.1f} standard errors. {HYPO}"
    )
    save(fig, cfg, "fig2_verification", {"e1.json": results_hash(cfg, "e1")}, caption)


if __name__ == "__main__":
    main()
