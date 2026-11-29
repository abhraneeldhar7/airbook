"""Stage 4: reading order, blocks and heading candidates.

Lines are grouped into paragraph runs first, then each run is classified.
A heading needs more than a larger font: it must be short, isolated, styled
differently from the body around it, and not one of a stack of similar lines,
which is exactly what a contents page looks like.

Headings keep their style signature so that wrapped heading lines can be joined
before sections are cut.
"""

from __future__ import annotations

import re

from . import clean
from .measure import digit_ratio, normalize, words
from .model import Block, Document, Line, Page, Typography

PARAGRAPH_BREAK = 0.35
INDENT_FACTOR = 1.2
STYLE_GAP = 0.12
WRAP_GAP = 0.3
HEADING_MAX_WORDS = 14
HEADING_MAX_LINES = 2
HEADING_MAX_CHARS = 80
HEADING_SIZE_RATIO = 1.12
CAPTION_PREFIX = ("figure", "fig.", "table", "plate", "illustration", "map", "chart", "exhibit")
LIST_MARKERS = ("-", "*", "•", "·", "▪", "◦", "→")
MONO_RATIO = 0.8
QUOTE_MIN_LINES = 2
DISPLAY_RUN = 3
MIN_COLUMN_LINES = 3
COLUMN_KEEP_RATIO = 0.7


def run(doc: Document) -> None:
    """Rebuild text blocks from lines. Tables read by the parser stay in flow."""
    page_blocks: dict[int, list[Block]] = {page.number: [] for page in doc.pages}
    for block in doc.blocks:
        if block.kind == "table":
            page_blocks[block.page].append(block)
    for page in doc.pages:
        if page.kind == "blank":
            page.lines = []
            continue
        content = [line for line in page.lines if line.role == "content"]
        if not content:
            continue
        for group in _groups(content, reading_order(content, page), doc.typography):
            block = _block(page, group, doc.typography)
            if block.text:
                page_blocks[page.number].append(block)
    ordered = _in_order(doc, page_blocks)
    _join_wrapped_headings(ordered)
    _mark_display(ordered)
    for index, block in enumerate(ordered):
        block.id = f"b{index}"
    doc.blocks = ordered


def _in_order(doc: Document, page_blocks: dict[int, list[Block]]) -> list[Block]:
    ordered: list[Block] = []
    for page in doc.pages:
        blocks = page_blocks[page.number]
        if any(block.kind == "table" for block in blocks):
            content = [line for line in page.lines if line.role == "content"]
            position = {id(line): index for index, line in enumerate(reading_order(content, page))}
            blocks.sort(key=lambda block: _position(page, block, position))
        else:
            blocks.sort(key=lambda block: (block.y, block.x))
        ordered.extend(blocks)
    return ordered


def _position(page: Page, block: Block, position: dict[int, int]) -> int:
    """Reading order index of the first line that falls inside the block."""
    best = len(position)
    for line in page.lines:
        if block.y - 1 <= line.y <= block.y + block.h + 1:
            best = min(best, position.get(id(line), best))
    return best


# ------------------------------------------------------------------ reading order


def reading_order(lines: list[Line], page: Page) -> list[Line]:
    """Recursive XY-cut on line boxes, then top to bottom."""
    if len(lines) < 4:
        return sorted(lines, key=lambda line: (line.y, line.x))
    columns = _cut_vertical(lines, page)
    if columns is None:
        return sorted(lines, key=lambda line: (line.y, line.x))
    ordered: list[Line] = []
    for column in columns:
        ordered.extend(reading_order(column, page))
    return ordered


def _cut_vertical(lines: list[Line], page: Page) -> list[list[Line]] | None:
    """Split on the widest empty gutter that has real content on both sides."""
    bins = 24
    width = page.width / bins
    filled = [0] * bins
    for line in lines:
        for index in range(max(0, int(line.x / width)), min(bins - 1, int(line.right / width)) + 1):
            filled[index] += 1
    gutter = _widest_gutter(filled, bins)
    if gutter is None:
        return None
    start, end = gutter
    left = [line for line in lines if line.right <= start * width + 2]
    right = [line for line in lines if line.x >= end * width - 2]
    if len(left) < MIN_COLUMN_LINES or len(right) < MIN_COLUMN_LINES:
        return None
    if len(left) + len(right) < COLUMN_KEEP_RATIO * len(lines):
        return None
    return [left, right]


def _widest_gutter(filled: list[int], bins: int) -> tuple[int, int] | None:
    best: tuple[int, int] | None = None
    start = None
    for index, count in enumerate(filled):
        if count == 0 and 2 <= index <= bins - 3:
            start = index if start is None else start
            continue
        if start is not None:
            if best is None or index - start > best[1] - best[0]:
                best = (start, index)
            start = None
    return best


# ------------------------------------------------------------------ grouping


def _groups(content: list[Line], ordered: list[Line], typography: Typography) -> list[list[Line]]:
    """Paragraph runs: break on a vertical gap, an indent change or a style change."""
    gap_limit = typography.spacing * (1.0 + PARAGRAPH_BREAK)
    indent = typography.body_size * INDENT_FACTOR
    size_gap = STYLE_GAP * max(typography.body_size, 1.0)
    groups: list[list[Line]] = []
    for line in ordered:
        if not groups:
            groups.append([line])
            continue
        group = groups[-1]
        previous = group[-1]
        # A wrapped heading closes only after its last line, however far it breaks below
        if _same_heading(group, line, typography):
            group.append(line)
            continue
        breaks = (
            line.y - previous.bottom > gap_limit
            or line.y - previous.y > gap_limit
            or abs(line.size - previous.size) > size_gap
            or line.mono != previous.mono
            or line.math != previous.math
            or (abs(line.x - previous.x) > indent and len(previous.text) < 45)
        )
        if breaks:
            groups.append([line])
        else:
            group.append(line)
    return groups


def _is_heading_style(group: list[Line], typography: Typography) -> bool:
    """Heading styled: larger than the body, or all caps, or bold and short."""
    first = group[0]
    size = max(line.size for line in group)
    caps = first.text.isupper() and any(char.isalpha() for char in first.text)
    larger = typography.body_size > 0 and size >= typography.body_size * HEADING_SIZE_RATIO
    return larger or caps or all(line.bold for line in group)


def _same_heading(group: list[Line], line: Line, typography: Typography) -> bool:
    """True when the line continues a heading set in the same style as the group.

    The first line is already heading styled, the gap is still that of a wrapped
    heading, and the incoming line is styled the same way.
    """
    if len(group) >= HEADING_MAX_LINES:
        return False
    if abs(line.size - group[0].size) > 1.0:
        return False
    if not _is_heading_style(group, typography):
        return False
    if line.y - group[-1].bottom > WRAP_GAP * typography.spacing:
        return False
    return not group[-1].text.rstrip().endswith((".", "?", "!", ":", ";"))


def _block(page: Page, group: list[Line], typography: Typography) -> Block:
    kind = _classify(group, _join(group), typography)
    # Code and formulas keep their own line breaks and their own hyphens
    text = normalize("\n".join(line.text for line in group)) if kind in ("code", "formula") else clean.join_lines(
        [line.text for line in group]
    )
    return Block(
        id="",
        page=page.number,
        kind=kind,
        text=text,
        x=min(line.x for line in group),
        y=min(line.y for line in group),
        w=max(line.right for line in group) - min(line.x for line in group),
        h=max(line.bottom for line in group) - min(line.y for line in group),
    )


def _classify(group: list[Line], text: str, typography: Typography) -> str:
    if not text:
        return "paragraph"
    if _ratio(group, "mono") >= MONO_RATIO:
        return "code"
    if _ratio(group, "math") >= MONO_RATIO:
        return "formula"
    if _is_list(group):
        return "list_item"
    if _is_caption(text):
        return "caption"
    if _is_heading(group, text, typography):
        return "heading"
    if _is_quote(group):
        return "quote"
    return "paragraph"


def _ratio(group: list[Line], field: str) -> float:
    return sum(1 for line in group if getattr(line, field)) / len(group)


def _is_list(group: list[Line]) -> bool:
    if len(group) != 1:
        return False
    text = group[0].text.strip()
    if text[:1] in LIST_MARKERS:
        return True
    head = text.split(" ", 1)[0]
    return head[:1].isdigit() and head.endswith((".", ")"))


def _is_caption(text: str) -> bool:
    """A short line that labels a numbered figure or table, not a passing mention."""
    lowered = text.lower()
    if len(text) > 120 or not re.search(r"\d", text):
        return False
    return any(lowered.startswith(prefix) for prefix in CAPTION_PREFIX)


def _is_heading(group: list[Line], text: str, typography: Typography) -> bool:
    count = len(words(text))
    if not count or count > HEADING_MAX_WORDS or len(text) > HEADING_MAX_CHARS:
        return False
    if len(group) > HEADING_MAX_LINES or digit_ratio(text) > 0.25:
        return False
    size = max(line.size for line in group)
    body = typography.body_size
    caps = text.isupper() and any(char.isalpha() for char in text)
    larger = body > 0 and size >= body * HEADING_SIZE_RATIO
    bold = all(line.bold for line in group)
    if not (larger or bold or caps):
        return False
    # A wrapped heading must not read like a sentence cut in half. A lowercase
    # continuation is fine for text set far larger than the body, which is a
    # display heading, but not for body sized bold text.
    if len(group) > 1:
        if _ends_sentence(group[-1].text.strip()):
            return False
        return larger or caps or not group[-1].text.strip()[:1].islower()
    return not _ends_sentence(text) or larger


def _ends_sentence(text: str) -> bool:
    return text.endswith((".", "?", "!", ":", ";", ",", "-", "—"))


def _is_quote(group: list[Line]) -> bool:
    """Italic prose. A single italic line is an aside or a running head, not a quote."""
    return len(group) >= QUOTE_MIN_LINES and all(line.italic for line in group) and len(_join(group)) > 120


def _join(group: list[Line]) -> str:
    return " ".join(line.text.strip() for line in group if line.text.strip())


# ------------------------------------------------------------------ headings


def _join_wrapped_headings(blocks: list[Block]) -> list[Block]:
    """A heading printed over two lines is one heading, not a parent and a child.

    The second line is styled like the first, follows on the next baseline, and
    does not close the headline like a sentence.
    """
    merged: list[Block] = []
    for block in blocks:
        previous = merged[-1] if merged else None
        if previous and _wrapped(previous, block):
            previous.text = f"{previous.text} {block.text}".strip()
            previous.h = max(previous.h, block.h)
            continue
        merged.append(block)
    return merged


def _wrapped(previous: Block, block: Block) -> bool:
    """A wrapped heading line sits on the next baseline of the same headline.

    Centring is not a condition, because the two lines of a centred headline
    rarely share the same left edge.
    """
    if previous.kind != "heading" or block.kind != "heading":
        return False
    if block.page != previous.page or block.y <= previous.y:
        return False
    if abs(block.h - previous.h) > 1.0:
        return False
    if block.y - (previous.y + previous.h) > 0.3 * previous.h:
        return False
    return not previous.text.rstrip().endswith((".", "?", "!", ":", ";"))


def _mark_display(blocks: list[Block]) -> None:
    """A stack of heading-like blocks is a contents page or a display block."""
    run: list[Block] = []

    def flush() -> None:
        if len(run) >= DISPLAY_RUN:
            for block in run:
                block.kind = "display"
        run.clear()

    for block in blocks:
        if block.kind == "heading":
            run.append(block)
        else:
            flush()
    flush()
