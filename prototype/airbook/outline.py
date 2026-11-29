"""Headings validated against the outline.

The outline is exact, so it is used as evidence. A heading whose text matches
an outline entry takes that entry's level. A section whose own heading is not in
the outline takes the title of the nearest outline chapter that starts inside
the section, which is how a chapter page with no printed title still gets named.
"""

from __future__ import annotations

from . import flow
from .measure import alnum
from .model import Document, Section

CHAPTER_LEVELS = (0, 1)
MIN_TITLE_CHARS = 3
MAX_NAME_DISTANCE = 2


def run(doc: Document) -> None:
    entries = [
        entry
        for entry in doc.facts.outline
        if entry["title"] and entry["page"] and len(alnum(entry["title"])) >= MIN_TITLE_CHARS
    ]
    if not entries:
        doc.manifest["outline"] = "absent"
        doc.toc = flow.toc(doc)
        return
    matched = sum(_level_for_title(section, entries) for section in doc.sections)
    named = sum(_name_from_outline(doc, section, entries) for section in doc.sections)
    doc.manifest["outline"] = f"{matched} levels, {named} titles"
    doc.toc = flow.toc(doc)


def _level_for_title(section: Section, entries: list[dict]) -> int:
    """Give the section the depth its own heading has in the outline."""
    key = alnum(section.title)
    for entry in entries:
        if alnum(entry["title"]) == key:
            section.level = min(entry["level"] + 1, 4)
            return 1
    return 0


def _name_from_outline(doc: Document, section: Section, entries: list[dict]) -> int:
    """Name a section after the outline chapter that opens it, when it has no title of its own."""
    if section.role != "main" or alnum(section.title) in {alnum(entry["title"]) for entry in entries}:
        return 0
    best: tuple[int, dict] | None = None
    for entry in entries:
        if entry["level"] not in CHAPTER_LEVELS:
            continue
        distance = entry["page"] - section.first_page
        if 0 <= distance <= MAX_NAME_DISTANCE and (best is None or distance < best[0]):
            best = (distance, entry)
    if not best:
        return 0
    section.title, section.level = best[1]["title"], 1
    return 1
