"""Stage 3: typography and marginalia.

A running head is not a string, it is a slot: a stable position with stable
style, filled on most pages. That is why a head whose text changes on every page
is still caught. Page numbers are found the same way, then confirmed by their
values stepping with the page order.

Every removed line stays on the page, never deleted, so the reader can show it
again.
"""

from __future__ import annotations

from collections import Counter

from .measure import is_number, label_value, roman_value
from .model import Document, Line, Page, Typography

LONG_LINE = 20
TOUCH_FACTOR = 2.0
SLOT_X_TOLERANCE = 0.05
RUNNING_HEAD_COVERAGE = 0.15
WATERMARK_COVERAGE = 0.70
MIN_SLOT_PAGES = 3
MAX_STEP = 4
EDGE_ZONE = 0.25
MIN_DISTINCT = 3
SKIP_KINDS = ("blank", "cover")


def run(doc: Document) -> None:
    doc.typography = _typography(doc)
    slots = _slots(doc)
    for page in doc.pages:
        for line in page.lines:
            line.role = _role(doc, page, line, slots)


def _typography(doc: Document) -> Typography:
    """Character weighted body size, leading and the extent of the text block.

    The leading is measured on body sized lines only. Larger heading lines carry
    extra space around them, which would otherwise inflate the estimate used to
    tell chrome from text.
    """
    sizes: Counter[float] = Counter()
    for page in doc.pages:
        if page.kind in SKIP_KINDS:
            continue
        for line in page.lines:
            sizes[round(line.size)] += len(line.text)
    body_size = float(sizes.most_common(1)[0][0]) if sizes else 10.0

    gaps: Counter[float] = Counter()
    long_lines: list[Line] = []
    lefts: Counter[float] = Counter()
    pages = [page for page in doc.pages if page.kind not in SKIP_KINDS] or doc.pages
    for page in pages:
        body = sorted(
            (
                line
                for line in page.lines
                if len(line.text) > LONG_LINE and abs(line.size - body_size) <= 0.15 * body_size
            ),
            key=lambda line: line.y,
        )
        long_lines.extend(body)
        lefts.update(round(line.x) for line in body)
        for top, bottom in zip(body, body[1:]):
            gap = bottom.y - top.y
            if 0 < gap < 40:
                gaps[round(gap, 1)] += 1
    spacing = float(gaps.most_common(1)[0][0]) if gaps else round(body_size * 1.3)
    return Typography(
        body_size=body_size,
        spacing=max(spacing, body_size),
        margin_left=float(min(lefts, default=0.0)),
        margin_right=float(max((line.right for line in long_lines), default=612.0)),
        band_top=float(min((line.y for line in long_lines), default=0.0)),
        band_bottom=float(max((line.bottom for line in long_lines), default=792.0)),
    )


# ------------------------------------------------------------------ margins


def _is_margin(page: Page, line: Line) -> bool:
    """Marginal means beyond the text block, not merely near a paper edge.

    A page number can be set in the body font far from the edge, so distance is
    not enough. Chrome sits beyond the first or last body line and is separated
    from the nearest body line by more than a leading. Another margin line on the
    same row is not a conflict, because running heads and numbers often share one.
    """
    if not _outside_text_block(page, line):
        return False
    return not _touches_body(page, line)


def _outside_text_block(page: Page, line: Line) -> bool:
    """Above the first body line on the page or below the last one.

    Rows shared with other margin lines are ignored, so a number set beside a
    running head is judged against the text below it, not against the head.
    """
    body = [
        other
        for other in page.lines
        if other is not line and len(other.text) > LONG_LINE and abs(other.y - line.y) >= line.h
    ]
    if not body:
        return False
    return line.y >= max(other.bottom for other in body) or line.y + line.h <= min(other.y for other in body)


def _touches_body(page: Page, line: Line) -> bool:
    reach = TOUCH_FACTOR * max(line.h, 1.0)
    for other in page.lines:
        if other is line or len(other.text) <= LONG_LINE:
            continue
        if 0 <= line.y - other.bottom < reach or 0 <= other.y - line.bottom < reach:
            return True
    return False


def _slot_key(page: Page, line: Line, body_size: float) -> tuple:
    """Kept for reports: a readable slot name for one line."""
    return ("top" if line.y < page.height * 0.5 else "bottom", _align(line, page))


def _slots(doc: Document) -> dict[tuple, dict]:
    """Group marginal lines by slot, then measure how often each slot is filled.

    Style is part of the slot so a bold running head is never merged with a
    lighter folio. Position is bucketed once per side, because a centred head
    whose text changes length still starts within the same part of the page.
    """
    pages = [page for page in doc.pages if page.kind not in SKIP_KINDS]
    if not pages:
        return {}
    groups: dict[tuple, list[tuple[Page, Line]]] = {}
    for page in pages:
        for line in page.lines:
            if _is_margin(page, line):
                groups.setdefault(_slot_key(page, line, doc.typography.body_size), []).append((page, line))
    slots: dict[tuple, dict] = {}
    for key, members in groups.items():
        # A running head is found by its slot alone, but page numbers are only
        # page numbers when their values step with the pages. A numbered slot
        # that repeats the same value, or carries a letter, is a divider or a
        # title page, not a folio.
        texts = {page.number: line.text.strip() for page, line in members}
        values = [label_value(text) for text in texts.values()]
        numeric = values and all(value is not None for value in values)
        if numeric and len(set(values)) < MIN_DISTINCT:
            numeric = False
        slots[key] = {
            "coverage": len(texts) / len(pages),
            "max_size": max(line.size for _, line in members),
            "numeric": bool(numeric),
            "sequence": _sequence(texts) if numeric else False,
        }
    return slots


def _style(line: Line, body_size: float) -> tuple:
    """Size relative to the body, rounded to the nearest size."""
    return (round(line.size / max(body_size, 1.0), 1), line.bold, line.italic)


def _align(line: Line, page: Page) -> str:
    """Where a line sits across the page: at either edge, or between them."""
    if line.x <= EDGE_ZONE * page.width or line.right >= (1.0 - EDGE_ZONE) * page.width:
        return "edge"
    return "centre"


def _slot_key(page: Page, line: Line, body_size: float) -> tuple:
    """Top or bottom, alignment, and style. The same key the report prints."""
    return ("top" if line.y < page.height * 0.5 else "bottom", _align(line, page), _style(line, body_size))


def _sequence(texts: dict[int, str]) -> bool:
    """True when the slot's values step with the page order, which means page numbers.

    The step is usually one, but a book that prints only right hand pages steps
    by two, and a few pages are always missing. Values must be plain numbers; a
    named slot such as a running head is never a page number, however often it
    fills the same place.
    """
    if len(texts) < MIN_SLOT_PAGES:
        return False
    ordered = sorted(texts.items())
    values = [label_value(text) for _, text in ordered]
    if any(value is None for value in values):
        return False
    steps = Counter(b - a for a, b in zip(values, values[1:]))
    if not steps:
        return False
    common, count = steps.most_common(1)[0]
    return count >= (len(steps) + 1) // 2 and 0 < abs(common) <= MAX_STEP


def _role(doc: Document, page: Page, line: Line, slots: dict[tuple, dict]) -> str:
    if not _is_margin(page, line):
        return "content"
    slot = slots.get(_slot_key(page, line, doc.typography.body_size))
    if slot is None:
        return "content"
    if slot["numeric"] and slot["sequence"]:
        return "number"
    if slot["coverage"] >= WATERMARK_COVERAGE and slot["max_size"] >= doc.typography.body_size * 1.4:
        return "watermark"
    if slot["coverage"] >= RUNNING_HEAD_COVERAGE:
        return "header" if line.y < page.height * 0.5 else "footer"
    return "content"

def _bare_number(text: str) -> bool:
    stripped = text.strip()
    return is_number(stripped) or roman_value(stripped) is not None


# ------------------------------------------------------------------ labels


def apply_labels(doc: Document) -> None:
    """Prefer the PDF's own labels, which are exact, then the detected numbers."""
    detected: dict[int, tuple[str, int | None]] = {}
    for page in doc.pages:
        numbers = [line for line in page.lines if line.role == "number"]
        if numbers:
            text = numbers[0].text.strip()
            detected[page.number] = (text, label_value(text))
    for index, page in enumerate(doc.pages):
        label = doc.facts.page_labels[index] if index < len(doc.facts.page_labels) else None
        value = label_value(label)
        if label and value is not None:
            page.label, page.label_value = label, value
            continue
        if label and label.strip() and value is None and not label.strip().isdigit():
            page.label, page.label_value = label, None
            continue
        if page.number in detected:
            page.label, page.label_value = detected[page.number]
