"""Step 3: lines to blocks.

The parser under splits paragraphs and invents block kinds, so paragraphs, headings, code and notes
are rebuilt here from indentation, size and spacing. Lines marked as furniture keep their own role.
"""

from __future__ import annotations

import re
from collections import Counter

from .book import Block, Book, Line, Page

LIST_MARKER = re.compile(r"^\s*(?:[-*\u2022]|\d+[.)]|[a-zA-Z][.)])\s+\S")
CAPTION = re.compile(r"^(?:Figure|Fig\.|Table|Plate|Illustration|Map)\s", re.IGNORECASE)
TERMINAL = ".!?:;"


def run(book: Book) -> dict:
    typography = book.meta.get("typography") or {}
    body = typography.get("body_size") or 10.0
    margin = typography.get("margin") or 0.0
    spacing = typography.get("spacing") or body * 1.2

    for page in book.pages:
        page.blocks = _blocks_for(page, body, margin, spacing)

    counts: Counter[str] = Counter()
    for page in book.pages:
        for block in page.blocks:
            counts[block.kind] += 1
    return {
        "blocks": sum(counts.values()),
        "kinds": dict(counts),
        "headings": counts.get("heading", 0),
        "paragraphs": counts.get("paragraph", 0),
    }


def _blocks_for(page: Page, body: float, margin: float, spacing: float) -> list[Block]:
    blocks: list[Block] = []
    content = [line for line in page.lines if line.role == "content"]
    text_width = max((line.right for line in content), default=page.width) - margin

    furniture = [line for line in page.lines if line.role != "content"]
    for line in furniture:
        blocks.append(_block(page, line, "paragraph", line.text, "furniture", [line]))

    runs: list[tuple[str, list[Line]]] = []
    previous: Line | None = None
    for line in content:
        tag = _tag(line, previous, page, body, margin, spacing, text_width)
        previous = line
        if tag == "paragraph" and runs and runs[-1][0] == "paragraph":
            above = runs[-1][1][-1]
            new = line.x >= margin + 0.5 * spacing
            if not new and above.w < 0.6 * text_width:
                new = abs(line.x - margin) < 2.0
            if new:
                runs.append((tag, [line]))
            else:
                runs[-1][1].append(line)
        elif runs and runs[-1][0] == tag:
            runs[-1][1].append(line)
        else:
            runs.append((tag, [line]))

    runs = [
        (tag, lines) if not (tag in ("quote", "list_item") and len(lines) < 2) else ("paragraph", lines)
        for tag, lines in runs
    ]

    for tag, lines in runs:
        text = _join(lines)
        blocks.append(_block(page, lines[0], tag, text, "content", lines))

    for hint in page.hints:
        x, y, width, height = hint["bbox"]
        if hint["kind"] == "table":
            cells = hint.get("cells") or []
            rows_ok = len(cells) >= 2 and all(len(row) >= 2 for row in cells)
            if not rows_ok or height < 1.5 * spacing or width < 0.25 * page.width:
                continue
            if _cell_text_flows(cells):
                continue
        if hint["kind"] == "figure" and not (0.04 <= width * height / (page.width * page.height) <= 0.95):
            continue
        blocks.append(
            Block(
                id=f"b{page.index:04d}_h{len(blocks):02d}",
                page=page.index,
                kind=hint["kind"],
                text=hint["text"],
                bbox=(x, y, x + width, y + height),
                lines=[],
                role="content",
                pages=[page.index],
            )
        )

    blocks.sort(key=lambda block: (block.bbox[1], block.bbox[0]))
    for index, block in enumerate(blocks):
        block.id = f"b{page.index:04d}_{index:02d}"
    return blocks


NUMBERED = re.compile(r"^\d+(?:\.\d+)*\s+\S")


def _tag(
    line: Line,
    previous: Line | None,
    page: Page,
    body: float,
    margin: float,
    spacing: float,
    width: float,
) -> str:
    if line.mono:
        return "code"
    if line.math:
        return "formula"
    if line.size >= body * 1.12:
        return "heading"
    if line.size < 0.9 * body and line.y > page.height * 0.6:
        return "note"
    short = 0 < len(line.text) <= 80 and line.w <= 0.75 * width
    gap = previous is None or line.y - previous.bottom >= 0.5 * spacing
    if short and CAPTION.match(line.text):
        return "caption"
    if short and line.text.isupper():
        return "heading"
    if short and line.bold and (gap or NUMBERED.match(line.text)):
        return "heading"
    if short and gap and NUMBERED.match(line.text) and line.size >= body * 0.95:
        return "heading"
    if line.x >= margin + 2 * spacing - 1:
        return "quote"
    if LIST_MARKER.match(line.text):
        return "list_item"
    return "paragraph"


def _cell_text_flows(cells: list[list[str]]) -> bool:
    """A table whose cells read as a sentence is really prose split on spaces."""
    breaks = 0
    pairs = 0
    for row in cells:
        for left, right in zip(row, row[1:]):
            pairs += 1
            if right[:1].islower() and not left.rstrip().endswith((".", ",", ";", ":")):
                breaks += 1
    return pairs > 0 and breaks / pairs >= 0.5


def _join(lines: list[Line]) -> str:
    parts: list[str] = []
    for line in lines:
        text = line.text.strip()
        if not text:
            continue
        if parts and parts[-1].endswith("-") and text[:1].islower():
            parts[-1] = parts[-1][:-1]
            parts.append(text)
        else:
            parts.append(text)
    return " ".join(parts)


def _block(page: Page, first: Line, kind: str, text: str, role: str, lines: list[Line]) -> Block:
    if role == "furniture":
        kind = "paragraph"
    marks = []
    if lines and all(line.italic for line in lines):
        marks = [{"start": 0, "end": len(text), "kind": "italic"}]
    return Block(
        id=f"b{page.index:04d}_{len(lines):02d}",
        page=page.index,
        kind=kind,
        text=text,
        bbox=(
            min(line.x for line in lines),
            min(line.y for line in lines),
            max(line.right for line in lines),
            max(line.bottom for line in lines),
        ),
        lines=[line.id for line in lines],
        role=role,
        pages=[page.index],
        marks=marks,
        size=max(line.size for line in lines),
        bold=all(line.bold for line in lines),
    )
