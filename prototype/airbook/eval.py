"""Checks against the page labels written by hand in notes/pdf_analysis.md.

Only the pages that carry a label are checked. Everything else is inspected by
eye through `python -m airbook report`.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import pipeline

LABELS = Path(__file__).resolve().parent.parent / "tests" / "labels.json"


def main() -> int:
    labels = json.loads(LABELS.read_text(encoding="utf-8"))
    directory = Path(labels["dir"])
    if not directory.is_absolute():
        directory = LABELS.parent.parent / directory
    failures = 0
    for book in labels["books"]:
        path = directory / book["file"]
        if not path.exists():
            print(f"skip      {book['file'][:34]} (not present)")
            continue
        doc = pipeline.analyse(pipeline.load(path))
        by_number = {page.number: page.kind for page in doc.pages}
        wrong = [
            (int(number), expected, by_number.get(int(number)))
            for number, expected in book["pages"].items()
            if by_number.get(int(number)) != expected
        ]
        headings = sum(1 for block in doc.blocks if block.kind == "heading")
        status = "ok  " if not wrong else "FAIL"
        print(
            f"{status} {book['file'][:34]:34} title={doc.identity.title!r:30.30} "
            f"sections={len(doc.sections):4} headings={headings:4} outline={doc.manifest.get('outline')}"
        )
        for number, expected, actual in wrong[:8]:
            print(f"       page {number}: expected {expected}, got {actual}")
        failures += len(wrong)
    print(f"\n{failures} page mismatches")
    return 1 if failures else 0
