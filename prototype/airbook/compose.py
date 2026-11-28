"""Step 5: stitch paragraphs across page boundaries.

A page break is a printing artifact, not a paragraph break. Only clear continuations are joined.
"""

from __future__ import annotations

from .book import Block, Book, Page

TERMINAL = (".", "!", "?", ":", ";", '"', "'", ")", "]")
CONTINUATIONS = {
    "and", "or", "but", "that", "which", "as", "with", "his", "her", "the", "a", "an",
    "in", "on", "at", "to", "of", "for", "from", "it", "he", "she", "they", "this",
    "these", "those", "was", "were", "is", "are", "had", "has", "have",
}


def run(book: Book) -> dict:
    pages = {page.index: page for page in book.pages}
    blocks: dict[str, tuple[Page, Block]] = {
        block.id: (page, block) for page in book.pages for block in page.blocks
    }

    merges = 0
    for section in book.sections:
        kept: list[str] = []
        for block_id in section.blocks:
            entry = blocks.get(block_id)
            if entry is None:
                continue
            page, block = entry
            if kept:
                previous_page, previous = blocks[kept[-1]]
                if _continues(previous, previous_page, block, page):
                    _merge(previous, block)
                    page.blocks.remove(block)
                    merges += 1
                    continue
            kept.append(block_id)
        section.blocks = kept

    return {"merges": merges}


def _continues(previous: Block, previous_page: Page, block: Block, page: Page) -> bool:
    if previous.kind != "paragraph" or block.kind != "paragraph":
        return False
    if previous.role != "content" or block.role != "content":
        return False
    if previous_page.index == page.index:
        return False
    if previous.text.rstrip().endswith(TERMINAL):
        return False
    first = block.text.lstrip()[:1]
    word = block.text.strip().split(" ", 1)[0].lower().strip(",.;:")
    if block.text.lstrip().startswith("-"):
        return True
    return first.islower() or first.isdigit() or word in CONTINUATIONS


def _merge(previous: Block, block: Block) -> None:
    if previous.text.endswith("-") and block.text[:1].islower():
        previous.text = previous.text[:-1] + block.text
    else:
        previous.text = previous.text.rstrip() + " " + block.text.lstrip()
    previous.pages = sorted(set(previous.pages) | set(block.pages))
    previous.lines.extend(block.lines)
    previous.bbox = (
        min(previous.bbox[0], block.bbox[0]),
        min(previous.bbox[1], block.bbox[1]),
        max(previous.bbox[2], block.bbox[2]),
        max(previous.bbox[3], block.bbox[3]),
    )
