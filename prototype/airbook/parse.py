"""Step 1: PDF to pages of lines.

The parser gives words. Everything after this stage works on lines, because lines are where page
furniture, indentation and spacing live.
"""

from __future__ import annotations

import re
from statistics import median

from liteparse import LiteParse

from .book import Book, Line, Page

BOLD = re.compile(r"bold|black|semibold|demi|heavy", re.IGNORECASE)
ITALIC = re.compile(r"italic|oblique", re.IGNORECASE)
MONO = re.compile(r"mono|courier|consolas|menlo|code|typewriter", re.IGNORECASE)
MATH = re.compile(r"cmmi|cmsy|msam|msbm|symbol|math", re.IGNORECASE)


def parse_book(path: str, ocr: bool = False) -> Book:
    parser = LiteParse(
        ocr_enabled=ocr,
        extract_blocks=True,
        extract_text_metadata=True,
        extract_images=False,
        output_format="json",
        quiet=True,
    )
    result = parser.parse(path)

    pages: list[Page] = []
    for index, raw in enumerate(result.pages):
        page = Page(
            index=index,
            source_page=raw.page_num,
            width=float(raw.width),
            height=float(raw.height),
        )
        page.lines = _build_lines(page.index, raw.text_items or [])
        page.lines = _reading_order(page.lines, page.width)
        page.hints = _hints(raw.blocks or [])
        page.empty = not page.lines
        pages.append(page)

    return Book(pages=pages, meta={"source": str(path), "pages": len(pages)})


def _hints(blocks: list) -> list[dict]:
    hints = []
    for block in blocks:
        if block.kind not in ("table", "figure"):
            continue
        box = block.bbox
        hints.append(
            {
                "kind": block.kind,
                "bbox": (float(box.x), float(box.y), float(box.width), float(box.height)),
                "text": (block.text or "").strip(),
                "rows": len(block.rows or []) if block.kind == "table" else 0,
                "cells": [
                    [cell.text for cell in row] for row in (block.rows or [])[:4]
                ]
                if block.kind == "table"
                else [],
            }
        )
    return hints


def _build_lines(page_index: int, items: list) -> list[Line]:
    """Group word items into lines, splitting a line when the gap is a column gutter."""
    words = [w for w in items if (w.text or "").strip()]
    if not words:
        return []

    words.sort(key=lambda w: (round(w.y, 1), w.x))

    rows: list[list] = []
    for word in words:
        if rows and abs(word.y - rows[-1][0].y) <= 3.0:
            rows[-1].append(word)
        else:
            rows.append([word])

    lines: list[Line] = []
    for row in rows:
        row.sort(key=lambda w: w.x)
        for segment in _split_row(row):
            lines.append(_line(page_index, len(lines), segment))
    return lines


def _split_row(row: list) -> list[list]:
    """Cut a row where one gap is far larger than the normal word gap."""
    gaps = [b.x - (a.x + a.width) for a, b in zip(row, row[1:])]
    positive = [g for g in gaps if g > 0]
    typical = median(positive) if positive else 2.0
    limit = max(8.0, 3.0 * typical)

    segments: list[list] = [[row[0]]]
    for gap, word in zip(gaps, row[1:]):
        if gap > limit:
            segments.append([word])
        else:
            segments[-1].append(word)
    return segments


def _line(page_index: int, order: int, words: list) -> Line:
    words = sorted(words, key=lambda w: w.x)
    parts: list[str] = []
    prev = None
    for word in words:
        if prev is not None:
            gap = word.x - (prev.x + prev.width)
            if gap > 0.15 * max(word.font_height or 10.0, 1.0):
                parts.append(" ")
        parts.append(word.text)
        prev = word

    text = "".join(parts).strip()
    x = min(w.x for w in words)
    right = max(w.x + w.width for w in words)
    height = max((w.font_height or 10.0) for w in words)
    bold_chars = sum(len(w.text) for w in words if BOLD.search(w.font_name or ""))
    italic_chars = sum(len(w.text) for w in words if ITALIC.search(w.font_name or ""))
    mono_chars = sum(len(w.text) for w in words if MONO.search(w.font_name or ""))
    math_chars = sum(len(w.text) for w in words if MATH.search(w.font_name or ""))

    return Line(
        id=f"L{page_index:04d}_{order:03d}",
        page=page_index,
        text=text,
        x=round(x, 1),
        y=round(min(w.y for w in words), 1),
        w=round(right - x, 1),
        h=round(height, 1),
        size=round(height, 1),
        bold=bold_chars * 2 > len(text),
        italic=italic_chars * 2 > len(text),
        mono=mono_chars * 2 > len(text),
        math=math_chars * 2 > len(text),
    )


def _reading_order(lines: list[Line], page_width: float) -> list[Line]:
    """Sort lines top to bottom, or column by column when the page is multi column."""
    if not lines:
        return lines

    columns = _columns(lines, page_width)
    if len(columns) < 2:
        return sorted(lines, key=lambda line: (line.y, line.x))

    band = 0
    keyed = []
    for line in lines:
        if line.w > 0.55 * page_width:
            band += 1
            keyed.append((band, -1, line.y, line.x, line))
            band += 1
            continue
        column = min(range(len(columns)), key=lambda i: abs(line.x - columns[i]))
        keyed.append((band, column, line.y, line.x, line))
    keyed.sort(key=lambda item: item[:3])
    return [item[4] for item in keyed]


def _columns(lines: list[Line], page_width: float) -> list[float]:
    """Return column start positions only when there is a real vertical gutter.

    A hanging indent and a sidebar both produce a second x cluster, and neither is a column.
    The test is that lines in the left cluster stop before the right cluster begins, and that
    the two clusters overlap vertically, which is what a gutter looks like.
    """
    if len(lines) < 8:
        return []

    starts = sorted(line.x for line in lines)
    groups: list[list[float]] = [[starts[0]]]
    for value in starts[1:]:
        if value - groups[-1][-1] <= 25.0:
            groups[-1].append(value)
        else:
            groups.append([value])

    strong = [group for group in groups if len(group) >= max(3, 0.2 * len(lines))]
    if len(strong) < 2:
        return []

    left_start = median(strong[0])
    right_start = median(strong[1])
    if right_start - left_start < 40.0:
        return []

    split = (left_start + right_start) / 2
    left = [line for line in lines if line.x < split]
    right = [line for line in lines if line.x >= split]
    if min(len(left), len(right)) < max(4, 0.15 * len(lines)):
        return []

    crossings = sum(1 for line in left if line.right > right_start - 2)
    if crossings > 0.1 * len(left):
        return []

    # Both sides must carry real text, not a caption strip or a few labels.
    left_chars = sum(len(line.text) for line in left)
    right_chars = sum(len(line.text) for line in right)
    total_chars = left_chars + right_chars
    if total_chars == 0:
        return []
    if min(left_chars, right_chars) < 0.25 * total_chars:
        return []
    if median(line.w for line in left) < 0.25 * page_width:
        return []
    if median(line.w for line in right) < 0.25 * page_width:
        return []

    top = max(min(line.y for line in left), min(line.y for line in right))
    bottom = min(max(line.y for line in left), max(line.y for line in right))
    span = max(line.bottom for line in lines) - min(line.y for line in lines)
    if span <= 0 or (bottom - top) < 0.3 * span:
        return []

    return [left_start, right_start]
