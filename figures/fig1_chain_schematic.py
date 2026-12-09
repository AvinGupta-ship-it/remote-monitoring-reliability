"""Figure 1: schematic of the monitoring-to-oversight chain (no data)."""

from __future__ import annotations

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

from common import HYPO, OKABE_ITO, config_from_argv, save, setup


def main() -> None:
    cfg = config_from_argv()
    setup()
    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 4.2)
    ax.axis("off")
    boxes = {
        "dpg": (0.3, 2.9, "Downhole gauge(s)\nworkover repair"),
        "spt": (0.3, 1.6, "Surface transmitters\nsite-visit repair"),
        "sis": (0.3, 0.3, "Logic / automatic\nshut-off (SIS)"),
        "logger": (2.6, 1.6, "Data logger\nbuffer B hours"),
        "power": (2.6, 0.3, "Power supply\n(grid or hybrid)"),
        "tel": (4.6, 1.6, "Telemetry\n1 or 2 paths"),
        "ctrl": (6.6, 1.6, "Operator control room\nalarm handling, review"),
        "reg": (8.5, 1.6, "Regulator\n(AOGCC)"),
        "insp": (6.6, 0.3, "Inspection visits\n(period I)"),
        "access": (4.6, 3.2, "Access state s(t)\nrepair logistics"),
    }
    colors = {
        "dpg": OKABE_ITO[0],
        "spt": OKABE_ITO[0],
        "sis": OKABE_ITO[3],
        "logger": OKABE_ITO[2],
        "power": OKABE_ITO[2],
        "tel": OKABE_ITO[1],
        "ctrl": OKABE_ITO[4],
        "reg": OKABE_ITO[4],
        "insp": OKABE_ITO[5],
        "access": "#777777",
    }
    for key, (x, y, text) in boxes.items():
        w = 1.7 if key != "ctrl" else 1.8
        ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                0.9,
                boxstyle="round,pad=0.02,rounding_size=0.08",
                fc="white",
                ec=colors[key],
                lw=1.4,
            )
        )
        ax.text(x + w / 2, y + 0.45, text, ha="center", va="center", fontsize=7.4)

    def arrow(a: tuple[float, float], b: tuple[float, float], style: str = "-", color: str = "#444444") -> None:
        ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=9, lw=1.0, color=color, linestyle=style))

    arrow((2.0, 3.35), (2.6, 2.3))
    arrow((2.0, 2.05), (2.6, 2.05))
    arrow((2.0, 0.75), (0.95, 1.6), style="--", color=OKABE_ITO[3])
    arrow((3.45, 1.2), (3.45, 1.6), color=OKABE_ITO[2])
    arrow((4.3, 2.05), (4.6, 2.05))
    arrow((6.3, 2.05), (6.6, 2.05))
    arrow((8.4, 2.05), (8.5, 2.05))
    arrow((8.4, 0.75), (8.9, 1.6), color=OKABE_ITO[5])
    arrow((5.45, 3.2), (5.45, 2.5), style=":", color="#777777")
    ax.text(7.55, 2.62, "24-hour report\n(compliance p_c)", ha="center", fontsize=6.8)
    ax.text(
        7.55,
        1.25,
        "real-time portal /\nperiodic submission /\nsemi-annual report",
        ha="center",
        fontsize=6.6,
    )
    ax.text(0.3, 4.0, "Field site", fontsize=8, weight="bold")
    ax.text(6.6, 4.0, "Oversight", fontsize=8, weight="bold")
    caption = (
        "Figure 1. Monitoring-to-oversight chain modelled in this study. Components alternate between "
        "up and down states; repairs needing a site visit depend on the access state. Anomaly awareness "
        "propagates through recording, forwarding (live or buffered), alarm handling, reporting, "
        "regulator data access and inspection. Schematic only; " + HYPO
    )
    save(fig, cfg, "fig1_chain_schematic", {}, caption)


if __name__ == "__main__":
    main()
