"""Step 6: page kinds and section roles.

Rules only for now. The two small models slot in here later and must not change the output shape.
"""

from __future__ import annotations

import re

from .book import Book

INDEX = re.compile(r"(?i)\bindex\b")
REFERENCE = re.compile(r"(?i)(notes?|bibliograph|references?|works cited|further reading|glossary)")
APPARATUS = re.compile(
    r"(?i)(contents|acknowledg|preface|foreword|introduction|about this edition|textual notes|dedicat|epigraph)"
)
IMPRINT = re.compile(r"(?i)(isbn|Â©|copyright|published by|all rights reserved|printed in)")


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

    total = max(1, len(book.sections) - 1)
    for index, section in enumerate(book.sections):
        title = section.title or ""
        page = book.pages[section.first_page] if section.first_page < len(book.pages) else None
        first_kind = page.kind if page else ""
        position = index / total

        if first_kind == "toc":
            section.role = "artifact"
        elif REFERENCE.search(title) or INDEX.search(title):
            section.role = "reference"
        elif first_kind == "divider":
            section.role = "back_matter" if position > 0.5 else "front_matter"
        elif first_kind in ("title", "copyright"):
            section.role = "front_matter"
        elif APPARATUS.search(title):
            section.role = "back_matter" if position > 0.5 else "front_matter"
        elif index == 0 and position < 0.1:
            section.role = "front_matter"
        else:
            section.role = "main"

        section.read_default = not (
            first_kind in ("title", "copyright", "toc", "divider")
            or section.role in ("reference", "artifact", "back_matter")
        )

