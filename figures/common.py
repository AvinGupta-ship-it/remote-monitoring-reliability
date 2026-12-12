"""Shared figure utilities: style, palette, result loading and provenance sidecars."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import matplotlib
import matplotlib.ticker

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from remotemon.config import RootConfig, load_config  # noqa: E402
from remotemon.provenance import sha256_of_file, sha256_of_text, write_sidecar  # noqa: E402

# Okabe-Ito palette (colorblind-safe); fixed assignment order, never cycled.
OKABE_ITO = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9"]
LINESTYLES = ["-", "--", "-.", ":"]
# One color and line style per architecture, the same in every figure.
ARCH_STYLE = {
    "A1": ("#000000", "-"),
    "A2": ("#0072B2", "--"),
    "A3": ("#E69F00", "-"),
    "A4": ("#009E73", "-."),
    "A5": ("#D55E00", "-"),
    "A6": ("#CC79A7", ":"),
    "A7": ("#56B4E9", "-"),
    "A8": ("#0072B2", "-"),
}
# Sequential (single-hue) palette for ordered series, light to dark.
SEQUENTIAL_BLUES = ["#9ecae1", "#6baed6", "#3182bd", "#08519c"]
HYPO = "Hypothetical scenario parameters; see Table 1."
# Text width of the documents (letter paper, 1 in margins); figures are drawn at this width so
# that the font sizes in matplotlibrc are the printed sizes.
TEXT_WIDTH_IN = 6.5

# Short, readable names for the architecture catalog, used in legends and tables.
ARCH_SHORT = {
    "A1": "A1 baseline",
    "A2": "A2 + 72 h buffer",
    "A3": "A3 + 2nd telemetry path",
    "A4": "A4 + 2nd transmitter set",
    "A5": "A5 + 2nd downhole gauge",
    "A6": "A6 hybrid power (replaces grid)",
    "A7": "A7 dual telemetry, transmitters, buffer",
    "A8": "A8 all redundancy, hybrid power",
}
ANOMALY_SHORT = {
    "injection_pressure": "injection pressure",
    "annulus_pressure": "annulus pressure",
    "monitoring_zone": "monitoring zone",
    "transient_pressure_24h": "transient pressure, 24 h",
}
ACCESS_SHORT = {"realtime": "real-time portal", "periodic": "periodic submission", "none": "report only"}
OUTPUT_SHORT = {
    "p_op_24h": "P(operator aware within 24 h)",
    "p_reg_30d": "P(regulator aware within 30 d)",
    "mean_op_h": "mean operator latency",
    "mean_reg_h": "mean regulator latency",
}


def arch_label(aid: str) -> str:
    return ARCH_SHORT.get(aid, aid)


def arch_style(aid: str) -> tuple[str, str]:
    """(color, line style) of an architecture, fixed across figures."""
    return ARCH_STYLE.get(aid, ("#777777", "-"))


def label_panels(axes: Any, labels: str = "abcdefgh") -> None:
    """Put (a), (b), ... at the top left corner outside each axes."""
    for ax, lab in zip(list(axes), labels, strict=False):
        ax.text(-0.02, 1.04, f"({lab})", transform=ax.transAxes, ha="right", va="bottom", fontsize=9, weight="bold")


def anomaly_label(name: str) -> str:
    return ANOMALY_SHORT.get(name, name.replace("_", " "))


def _register_latin_modern() -> None:
    """Register the Latin Modern Roman OpenType fonts of the TeX installation, if present."""
    if shutil.which("kpsewhich") is None:
        return
    try:
        out = subprocess.run(
            ["kpsewhich", "lmroman10-regular.otf"], capture_output=True, text=True, check=False, timeout=20
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return
    if not out:
        return
    for f in Path(out).parent.glob("lmroman10-*.otf"):
        font_manager.fontManager.addfont(str(f))


def setup() -> None:
    _register_latin_modern()
    plt.style.use(str(ROOT / "matplotlibrc"))


def load(cfg: RootConfig, name: str) -> dict[str, Any]:
    path = ROOT / cfg.results_dir / "experiments" / f"{name}.json"
    return json.loads(path.read_text())


def results_hash(cfg: RootConfig, name: str) -> str:
    return sha256_of_file(ROOT / cfg.results_dir / "experiments" / f"{name}.json")


def save(fig: Any, cfg: RootConfig, stem: str, inputs: dict[str, str], caption: str) -> None:
    out = ROOT / cfg.results_dir / "figures"
    out.mkdir(parents=True, exist_ok=True)
    pdf = out / f"{stem}.pdf"
    fig.savefig(pdf)
    fig.savefig(out / f"{stem}.png", dpi=200)
    write_sidecar(pdf, sha256_of_text(cfg.model_dump_json()), cfg.seed, inputs, {"caption": caption})
    (out / f"{stem}.caption.txt").write_text(caption + "\n")
    plt.close(fig)


def style_for(i: int) -> tuple[str, str]:
    """Color and line style for series index i (6 hues x 4 styles, fixed order)."""
    return OKABE_ITO[i % len(OKABE_ITO)], LINESTYLES[(i // len(OKABE_ITO)) % len(LINESTYLES)]


HOUR_TICKS = [1, 6, 24, 168, 720, 4380, 17520]
HOUR_LABELS = ["1 h", "6 h", "1 d", "1 wk", "30 d", "6 mo", "2 yr"]


def hours_axis(ax: Any, which: str = "x", lo: float = 1.0, hi: float = 17520.0) -> None:
    """Log axis in hours with ticks labeled in readable units between ``lo`` and ``hi``."""
    ticks = [t for t in HOUR_TICKS if lo <= t <= hi]
    labels = [lab for t, lab in zip(HOUR_TICKS, HOUR_LABELS, strict=True) if lo <= t <= hi]
    if which == "x":
        ax.set_xscale("log")
        ax.set_xlim(lo, hi)
        ax.set_xticks(ticks)
        ax.set_xticklabels(labels)
        ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    else:
        ax.set_yscale("log")
        ax.set_ylim(lo, hi)
        ax.set_yticks(ticks)
        ax.set_yticklabels(labels)
        ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())


def config_from_argv() -> RootConfig:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "configs" / "paper.yaml"))
    args = ap.parse_args()
    return load_config(args.config)
