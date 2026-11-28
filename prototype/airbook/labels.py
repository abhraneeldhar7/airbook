"""Step 6: page kinds and section roles.

Rules only for now. The two small models slot in here later and must not change the output shape.
"""

from __future__ import annotations

import re

from .book import Book, Section

INDEX = re.compile(r"(?i)\bindex\b")
REFERENCE = re.compile(r"(?i)(notes?|bibliograph|references?|works cited|further reading|glossary)")
APPARATUS = re.compile(
    r"(?i)(contents|acknowledg|preface|foreword|introduction|about this edition|textual notes|dedicat|epigraph)"
)
IMPRINT = re.compile(r"(?i)(isbn|©|copyright|published by|all rights reserved|printed in)")

MAIN_WORDS = 250


def run(book: Book) -> dict:
    _page_kinds(book)
    _section_roles(book)

    pages: dict[str, int] = {}
    for page in book.pages:
        pages[page.kind] = pages.get(page.kind, 0) + 1
    roles: dict[str, int] = {}
    for section in book.sections:
        roles[section.role] = roles.get(section.role, 0) + 1
    return {"page_kinds": pages, "section_roles": roles}


def _page_kinds(book: Book) -> None:
    previous = None
    for page in book.pages:
        content = [block for block in page.blocks if block.role == "content"]
        words = sum(len(block.text.split()) for block in content)
        heading = next((block for block in content if block.kind == "heading"), None)
        text = " ".join(block.text for block in content)

        if page.empty:
            page.kind = "blank"
        elif page.kind == "toc":
            pass
        elif page.index == 0:
            page.kind = "title"
        elif IMPRINT.search(text) and words < 250:
            page.kind = "copyright"
        elif words <= 12:
            page.kind = "divider"
        elif heading:
            page.kind = "section_start"
        else:
            page.kind = "content"

        if previous == "toc" and page.kind == "content" and words < 60:
            page.kind = "dedication_epigraph"
        previous = page.kind


def _section_roles(book: Book) -> None:
    if not book.sections:
        return

    words = _word_counts(book)
    totals = [sum(words.get(block_id, 0) for block_id in section.blocks) for section in book.sections]
    main = [index for index, total in enumerate(totals) if total >= MAIN_WORDS]
    first_main = main[0] if main else 0
    last_main = main[-1] if main else len(totals) - 1

    for index, section in enumerate(book.sections):
        title = section.title or ""
        first_kind = book.pages[section.first_page].kind if section.first_page < len(book.pages) else ""
        position = index / max(1, len(book.sections) - 1)

        if first_kind == "toc":
            section.role = "artifact"
        elif REFERENCE.search(title) or INDEX.search(title):
            section.role = "reference"
        elif index < first_main:
            section.role = "front_matter"
        elif index > last_main:
            section.role = "back_matter"
        else:
            section.role = "main"

        if section.role in ("main", "front_matter") and APPARATUS.search(title):
            section.role = "back_matter" if position > 0.6 else "front_matter"

        if first_kind == "divider":
            section.role = "back_matter" if position > 0.5 else "front_matter"

        section.read_default = not (
            first_kind in ("title", "copyright", "toc", "divider")
            or section.role in ("reference", "artifact", "back_matter")
        )


def _word_counts(book: Book) -> dict[str, int]:
    counts: dict[str, int] = {}
    for page in book.pages:
        for block in page.blocks:
            counts[block.id] = len(block.text.split())
    return counts
