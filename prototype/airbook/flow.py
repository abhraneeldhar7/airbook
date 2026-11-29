"""Stage 5: sections and page anchors.

Pages are anchors. A section starts at a heading that sits inside the main body
flow, never at a page boundary, so a book cannot explode into one section per
page. Everything before the first chapter is front matter, which the reader may
hide but never loses.

A paragraph that a page break split is stitched into one block first, so the
reader never sees a dangling half sentence at the foot of a page.
"""

from __future__ import annotations

from . import clean
from .measure import normalize_key
from .model import Block, Document, Section

MIN_BODY_LINES = 6
LONG_LINE = 60
MAX_HEADING_REPEAT = 3


def run(doc: Document) -> None:
    body = _body_pages(doc)
    doc.blocks = _join_cross_page(doc.blocks)
    doc.blocks = _across_pages(doc.blocks)
    _drop_repeated_headings(doc.blocks, body)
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


def _across_pages(blocks: list[Block]) -> list[Block]:
    """Point every block at all the pages it spans.

    A block that runs on past its page break covers the pages in between, so a
    reader can tell which page a passage came from without losing the reading
    flow.
    """
    for index, block in enumerate(blocks):
        following = blocks[index + 1] if index + 1 < len(blocks) else None
        span = set(block.pages)
        if following is not None and max(block.pages) < following.page:
            span.update(range(block.page, following.page + 1))
        block.pages = sorted(span)
    return blocks


def _drop_repeated_headings(blocks: list[Block], body: set[int]) -> None:
    """A heading printed again and again is a running head, not a chapter start."""
    seen: dict[str, list[Block]] = {}
    for block in blocks:
        if block.kind == "heading":
            seen.setdefault(normalize_key(block.text), []).append(block)
    for group in seen.values():
        if len(group) <= MAX_HEADING_REPEAT:
            continue
        for block in group:
            if block.page in body:
                block.kind = "paragraph"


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
            previous.text = clean.stitch(previous.text, block.text)
            previous.pages = sorted({*previous.pages, block.page})
            previous.h = max(previous.h, block.h)
            continue
        merged.append(block)
    return merged


def _continues(previous: Block, block: Block) -> bool:
    if previous.kind != "paragraph" or block.kind != "paragraph":
        return False
    if max(previous.pages) != block.page - 1:
        return False
    return clean.continues(previous.text, block.text)


def _sections(doc: Document, body: set[int]) -> list[Section]:
    """Cut the block list into chapters. The page before the cut ends the previous one."""
    sections: list[Section] = []
    current = Section(id="s0", title="Front Matter", level=0, role="front")
    for block in doc.blocks:
        if block.kind == "heading" and block.page in body and kind_of(doc, block.page) == "content":
            current.last_page = max(current.last_page, block.page - 1, _last_page_of(current, doc))
            sections.append(current)
            current = Section(id=f"s{len(sections)}", title=block.text, level=1, first_page=block.page, role="main")
        current.blocks.append(block.id)
        current.last_page = max(current.last_page, max(block.pages))
    sections.append(current)
    _drop_empty_tail(sections)
    _read_default(doc, sections)
    for section in sections:
        section.last_page = max(section.first_page, section.last_page)
    return sections


def _last_page_of(section: Section, doc: Document) -> int:
    by_id = {block.id: block for block in doc.blocks}
    pages = [max(by_id[block_id].pages) for block_id in section.blocks if block_id in by_id]
    return max(pages, default=0)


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
