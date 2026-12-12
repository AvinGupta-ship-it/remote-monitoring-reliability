"""Figure 6: automatic shut-off PFD versus proof-test interval (E5)."""

from __future__ import annotations

import matplotlib.pyplot as plt

from common import HYPO, OKABE_ITO, SEQUENTIAL_BLUES, config_from_argv, load, results_hash, save, setup


def main() -> None:
    cfg = config_from_argv()
    setup()
    e5 = load(cfg, "e5")
    curves = e5["curves"]
    months = [c["proof_test_months"] for c in curves]
    fig, ax = plt.subplots(figsize=(5.2, 4.2))
    ax.plot(
        months, [c["pfd_1oo1"] for c in curves], color=OKABE_ITO[3], marker="o", ms=3, label="single channel (1oo1)"
    )
    betas = sorted(curves[0]["pfd_1oo2"].keys(), key=float)
    for bi, b in enumerate(betas):
        ax.plot(
            months,
            [c["pfd_1oo2"][b] for c in curves],
            color=SEQUENTIAL_BLUES[bi + (len(SEQUENTIAL_BLUES) - len(betas))],
            ls="--",
            marker="s",
            ms=3,
            label=f"redundant pair (1oo2), $\\beta$ = {float(b):g}",
        )
    for ch in e5["checks"]:
        ax.errorbar(
            ch["proof_test_months"],
            ch["pfd_simulated"],
            yerr=2 * ch["se"],
            fmt="k_",
            ms=7,
            capsize=2,
            lw=0.8,
            label="simulation check" if ch is e5["checks"][0] else None,
        )
    ax.set_xscale("log")
    ax.set_xticks(months)
    ax.set_xticklabels([f"{m:g}" for m in months])
    ax.set_yscale("log")
    ax.set_xlabel("proof-test interval (months)")
    ax.set_ylabel("average probability of failure on demand")
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=2, fontsize=8, bbox_to_anchor=(0.5, 0.0))
    fig.get_layout_engine().set(rect=(0, 0.2, 1, 0.8))
    caption = (
        "Figure 6. Average probability of failure on demand of the automatic shut-off function against the "
        "proof-test interval (E5) for a single channel (1oo1) and a redundant channel pair (1oo2) with "
        f"beta-factor common cause (light to dark: increasing beta); lambda_DU = {e5['lambda_du']:.2g}/h "
        f"(hypothetical) plus a per-demand term of {e5['p_demand']:.2g}. Black ticks: simulation of hidden "
        f"failures, proof tests and random demands (two standard errors) at beta = {e5['checks'][0]['beta']:g}. " + HYPO
    )
    save(fig, cfg, "fig6_sis_pfd", {"e5.json": results_hash(cfg, "e5")}, caption)


if __name__ == "__main__":
    main()
