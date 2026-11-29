"""Stage 5: sections and page anchors.

Pages are anchors. A section starts at a heading that sits inside the main body
flow, never at a page boundary, so a book cannot explode into one section per
page. Everything before the first chapter is front matter, which the reader may
hide but never loses.
"""

from __future__ import annotations

from .model import Block, Document, Section

MIN_BODY_LINES = 6
LONG_LINE = 60
MIN_PARAGRAPH_LEN = 40
TERMINAL = (".", "?", "!", ":", ";", '"', "”")


def run(doc: Document) -> None:
    body = _body_pages(doc)
    doc.blocks = _join_cross_page(doc.blocks)
    doc.sections = _sections(doc, body)


def toc(doc: Document) -> list[dict]:
    """Reading list: every section the reader shows by default."""
    return [
        {
            "title": section.title,
            "level": section.level,
            "page": section.first_page,
            "label": label_of(doc, section.first_page),
            "section": section.id,
        }
        for section in doc.sections
        if section.read_default and section.title
    ]


def label_of(doc: Document, number: int) -> str | None:
    page = next((page for page in doc.pages if page.number == number), None)
    return page.label if page else None


def kind_of(doc: Document, number: int) -> str:
    page = next((page for page in doc.pages if page.number == number), None)
    return page.kind if page else "content"


def _body_pages(doc: Document) -> set[int]:
    """Pages that carry real body text. Only there can a chapter start."""
    pages: set[int] = set()
    for page in doc.pages:
        long_lines = [line for line in page.lines if line.role == "content" and len(line.text) > LONG_LINE]
        if page.kind == "content" and len(long_lines) >= MIN_BODY_LINES:
            pages.add(page.number)
    return pages


def _join_cross_page(blocks: list[Block]) -> list[Block]:
    """A paragraph split by a page break becomes one block, tagged with both pages."""
    merged: list[Block] = []
    for block in blocks:
        block.pages = block.pages or [block.page]
        previous = merged[-1] if merged else None
        if previous and _continues(previous, block):
            previous.text = f"{previous.text} {block.text}".strip()
            previous.pages = sorted({*previous.pages, block.page})
            previous.h = max(previous.h, block.h)
            continue
        merged.append(block)
    return merged


def _continues(previous: Block, block: Block) -> bool:
    if previous.kind != "paragraph" or block.kind != "paragraph":
        return False
    if max(previous.pages) != block.page - 1 or len(previous.text) < MIN_PARAGRAPH_LEN:
        return False
    if previous.text.endswith(TERMINAL):
        return False
    first = block.text.split(" ", 1)[0] if block.text else ""
    return bool(first) and (first.islower() or previous.text.endswith("-"))


def _sections(doc: Document, body: set[int]) -> list[Section]:
    sections: list[Section] = []
    current = Section(id="s0", title="Front Matter", level=0, role="front")
    for block in doc.blocks:
        if block.kind == "heading" and block.page in body and kind_of(doc, block.page) == "content":
            current.last_page = max(current.last_page, block.page - 1)
            sections.append(current)
            current = Section(id=f"s{len(sections)}", title=block.text, level=1, first_page=block.page, role="main")
        current.blocks.append(block.id)
        current.last_page = max(current.last_page, max(block.pages))
    sections.append(current)
    _drop_empty_tail(sections)
    _read_default(doc, sections)
    return sections


def _drop_empty_tail(sections: list[Section]) -> None:
    """A trailing section holding only its own heading is not a section."""
    while len(sections) > 1 and sections[-1].role == "main" and len(sections[-1].blocks) <= 1:
        sections.pop()


def _read_default(doc: Document, sections: list[Section]) -> None:
    for section in sections:
        if section.role == "main":
            section.read_default = True
        else:
            section.read_default = kind_of(doc, section.first_page) not in ("toc", "title", "cover", "blank")
