"""Fetch the raw inputs listed in data/MANIFEST.yaml and verify their checksums.

Usage: python scripts/fetch_data.py [--verify-only]

The analysis pipeline itself reads only the transcribed tables under data/transcribed/,
so the raw documents are needed for auditing the transcriptions, not for `make all`.
Regulations.gov serves attachments from downloads.regulations.gov, which refuses some
command-line clients; when a download fails the script prints the URL so that the file
can be saved through a browser into the listed path.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import yaml

ROOT = Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(url: str, dest: Path) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        req = Request(url, headers={"User-Agent": "remotemon-fetch-data/1.0"})
        with urlopen(req, timeout=120) as resp, dest.open("wb") as f:
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
        return True
    except (HTTPError, URLError, OSError) as exc:
        print(f"  download failed ({exc}); save {url} to {dest} manually")
        return False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify-only", action="store_true", help="do not download; verify present files")
    args = ap.parse_args(argv)
    manifest: dict[str, Any] = yaml.safe_load((ROOT / "data" / "MANIFEST.yaml").read_text())
    failures = 0
    missing = 0
    for src in manifest["sources"]:
        path = src.get("path")
        expected = src.get("sha256")
        if not path or not expected:
            continue
        dest = ROOT / path
        if not dest.exists():
            if args.verify_only:
                print(f"absent  {path} (run scripts/fetch_data.py to download)")
                missing += 1
                continue
            print(f"fetch   {path}")
            if not fetch(src["url"], dest):
                missing += 1
                continue
        got = sha256(dest)
        if got != expected:
            print(f"MISMATCH {path}: expected {expected[:12]}..., got {got[:12]}...")
            failures += 1
        else:
            print(f"ok      {path}")
    print(f"{failures} checksum failures, {missing} files absent")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
