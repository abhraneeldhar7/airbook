"""Headings validated against the outline.

The outline is exact, so it is used as evidence. A heading whose text matches
an outline entry takes that entry's level. A section that starts on the page an
outline chapter points at takes that chapter's title.
"""

from __future__ import annotations

from . import flow
from .measure import alnum
from .model import Document

CHAPTER_LEVELS = (0, 1)
MIN_TITLE_CHARS = 3


def run(doc: Document) -> None:
    entries = [
        entry for entry in doc.facts.outline if entry["title"] and entry["page"] and len(alnum(entry["title"])) >= MIN_TITLE_CHARS
    ]
    if not entries:
        doc.manifest["outline"] = "absent"
        doc.toc = flow.toc(doc)
        return
    matched = _apply(doc, entries)
    doc.manifest["outline"] = f"{matched}/{len(entries)}"
    doc.toc = flow.toc(doc)


def _apply(doc: Document, entries: list[dict]) -> int:
    by_title = {alnum(entry["title"]): entry for entry in entries}
    by_page: dict[int, list[dict]] = {}
    for entry in entries:
        by_page.setdefault(entry["page"], []).append(entry)
    matched = 0
    for section in doc.sections:
        match = by_title.get(alnum(section.title))
        if match:
            section.level = min(match["level"] + 1, 4)
            matched += 1
            continue
        if section.role != "main":
            continue
        chapter = _chapter_at(by_page, section.first_page)
        if chapter:
            section.title, section.level = chapter["title"], 1
            matched += 1
    return matched


def _chapter_at(by_page: dict[int, list[dict]], page: int) -> dict | None:
    for offset in (0, 1):
        for entry in by_page.get(page + offset, []):
            if entry["level"] in CHAPTER_LEVELS:
                return entry
    return None
