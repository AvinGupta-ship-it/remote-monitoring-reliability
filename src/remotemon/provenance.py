"""Output provenance sidecars (Section 2.1.5 of the project manual)."""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

PACKAGES = ("numpy", "scipy", "networkx", "SALib", "matplotlib", "pydantic", "pint")


def git_commit(cwd: Path | None = None) -> str:
    """Current git commit hash, or 'unknown' outside a repository."""
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True, cwd=cwd)
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def sha256_of_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_of_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def package_versions() -> dict[str, str]:
    out: dict[str, str] = {"python": platform.python_version()}
    for p in PACKAGES:
        try:
            out[p] = metadata.version(p)
        except metadata.PackageNotFoundError:
            out[p] = "missing"
    return out


def write_sidecar(
    output_path: Path,
    config_hash: str,
    seed: int,
    inputs: dict[str, str],
    extra: dict[str, Any] | None = None,
) -> Path:
    """Write ``<output>.provenance.json`` next to an output file."""
    side = output_path.with_suffix(output_path.suffix + ".provenance.json")
    doc: dict[str, Any] = {
        "output": output_path.name,
        "created_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "config_sha256": config_hash,
        "seed": seed,
        "input_sha256": inputs,
        "packages": package_versions(),
    }
    if extra:
        doc.update(extra)
    side.write_text(json.dumps(doc, indent=2, sort_keys=True))
    return side


def transcribed_checksums(root: Path) -> dict[str, str]:
    """Checksums of the transcribed and configuration inputs used by the pipeline."""
    out: dict[str, str] = {}
    for p in sorted((root / "data" / "transcribed").glob("*.csv")):
        out[str(p.relative_to(root))] = sha256_of_file(p)
    for p in sorted((root / "configs").glob("*.yaml")):
        out[str(p.relative_to(root))] = sha256_of_file(p)
    return out
