"""Verify every DOI in a BibTeX file against Crossref metadata (Section 2.5).

Usage: python scripts/check_refs.py comment/references.bib [--offline]

For each entry with a ``doi`` field the DOI is resolved through the Crossref API
and the title, first author's family name and year are compared with the entry.
Mismatches fail the build. ``--offline`` only checks that entries are well formed.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ENTRY_RE = re.compile(r"@(\w+)\s*\{\s*([^,]+),(.*?)\n\}", re.S)
FIELD_RE = re.compile(r"(\w+)\s*=\s*(\{(?:[^{}]|\{[^{}]*\})*\}|\"[^\"]*\"|\w+)")


def parse_bib(text: str) -> list[dict[str, str]]:
    entries = []
    for m in ENTRY_RE.finditer(text):
        fields = {"type": m.group(1), "key": m.group(2).strip()}
        for f in FIELD_RE.finditer(m.group(3)):
            v = f.group(2).strip()
            if v[0] in '{"':
                v = v[1:-1]
            fields[f.group(1).lower()] = v
        entries.append(fields)
    return entries


def normalise(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"\\[a-zA-Z]+", "", s)
    s = re.sub(r"[{}]", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s.lower())
    return s.strip()


def crossref(doi: str, attempts: int = 6) -> dict[str, Any]:
    """Resolve a DOI through Crossref, retrying with backoff when rate-limited."""
    req = Request(f"https://api.crossref.org/works/{doi}", headers={"User-Agent": "remotemon-check-refs/1.0"})
    delay = 2.0
    for attempt in range(attempts):
        try:
            with urlopen(req, timeout=30) as resp:
                return json.load(resp)["message"]
        except HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < attempts - 1:
                time.sleep(delay)
                delay *= 2
                continue
            raise
    raise URLError("unreachable")


def check_entry(e: dict[str, str], offline: bool) -> list[str]:
    problems: list[str] = []
    for req in ("title", "year"):
        if req not in e:
            problems.append(f"{e['key']}: missing {req}")
    if "doi" not in e or offline:
        return problems
    try:
        m = crossref(e["doi"])
    except (URLError, OSError, KeyError, ValueError) as exc:
        return [f"{e['key']}: DOI {e['doi']} could not be resolved ({exc})"]
    cr_title = normalise((m.get("title") or [""])[0])
    bib_title = normalise(e["title"])
    if not cr_title or not (bib_title[:40] in cr_title or cr_title[:40] in bib_title):
        problems.append(f"{e['key']}: title mismatch\n  bib: {e['title']}\n  crossref: {(m.get('title') or [''])[0]}")
    authors = m.get("author") or []
    if authors and "author" in e:
        fam = normalise(authors[0].get("family", ""))
        bib_first = normalise(e["author"].split(" and ")[0].split(",")[0])
        if fam and fam.split()[-1] not in bib_first:
            problems.append(f"{e['key']}: first author mismatch (bib {bib_first!r}, crossref {fam!r})")
    issued = m.get("issued", {}).get("date-parts", [[None]])[0][0]
    if issued is not None and str(issued) != e.get("year", ""):
        if not (m.get("type") == "monograph" and abs(int(issued) - int(e["year"])) <= 1):
            problems.append(f"{e['key']}: year mismatch (bib {e.get('year')}, crossref {issued})")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("bibfile")
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args(argv)
    entries = parse_bib(Path(args.bibfile).read_text())
    if not entries:
        print("no entries found", file=sys.stderr)
        return 1
    problems: list[str] = []
    for e in entries:
        p = check_entry(e, args.offline)
        if "doi" in e and not args.offline:
            time.sleep(1.0)  # pace requests to the public Crossref API
        status = "ok" if not p else "FAIL"
        print(f"{status:4s} {e['key']} {e.get('doi', '(no doi)')}")
        problems.extend(p)
    for p in problems:
        print(p, file=sys.stderr)
    print(f"{len(entries)} entries checked, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
