"""Shared figure utilities: style, palette, result loading and provenance sidecars."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from remotemon.config import RootConfig, load_config  # noqa: E402
from remotemon.provenance import sha256_of_file, sha256_of_text, write_sidecar  # noqa: E402

# Okabe-Ito palette (colorblind-safe); fixed assignment order, never cycled.
OKABE_ITO = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9"]
LINESTYLES = ["-", "--", "-.", ":"]
HYPO = "Hypothetical scenario parameters; see Table 1."


def setup() -> None:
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
    """Colour and line style for series index i (6 hues x 4 styles, fixed order)."""
    return OKABE_ITO[i % len(OKABE_ITO)], LINESTYLES[(i // len(OKABE_ITO)) % len(LINESTYLES)]


def hours_axis(ax: Any, which: str = "x") -> None:
    ticks = [1, 24, 168, 720, 8760]
    labels = ["1 h", "1 d", "1 wk", "30 d", "1 yr"]
    if which == "x":
        ax.set_xscale("log")
        ax.set_xticks(ticks)
        ax.set_xticklabels(labels)
    else:
        ax.set_yscale("log")
        ax.set_yticks(ticks)
        ax.set_yticklabels(labels)


def config_from_argv() -> RootConfig:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "configs" / "paper.yaml"))
    args = ap.parse_args()
    return load_config(args.config)
