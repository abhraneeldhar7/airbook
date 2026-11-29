"""Stage 3: typography and marginalia.

A running head is not a string, it is a slot: a stable position with stable
style, occupied on most pages. That is why a head whose text changes on every
page is still caught. Page numbers are detected separately as an increasing
numeric sequence, including a restart from roman front matter to arabic body.

Every removed line is kept on the page, never deleted, so the reader can show
it again.
"""

from __future__ import annotations

from collections import Counter

from .measure import is_number, label_value, roman_value
from .model import Document, Line, Page, Typography

LONG_LINE = 20
MARGIN_ZONE = 0.10
TOUCH_FACTOR = 2.0
SLOT_X_TOLERANCE = 0.02
SLOT_SIZE_TOLERANCE = 0.10
RUNNING_HEAD_COVERAGE = 0.35
WATERMARK_COVERAGE = 0.70
MIN_SLOT_PAGES = 3
SKIP_KINDS = ("blank", "cover")


def run(doc: Document) -> None:
    doc.typography = _typography(doc)
    slots = _slots(doc)
    for page in doc.pages:
        for line in page.lines:
            line.role = _role(doc, page, line, slots)


def _typography(doc: Document) -> Typography:
    """Character weighted body size, leading and the extent of the text block."""
    sizes: Counter[float] = Counter()
    gaps: Counter[float] = Counter()
    long_lines: list[Line] = []
    lefts: Counter[float] = Counter()
    pages = [page for page in doc.pages if page.kind not in SKIP_KINDS] or doc.pages
    for page in pages:
        for line in page.lines:
            sizes[round(line.size)] += len(line.text)
        lines = sorted((line for line in page.lines if len(line.text) > LONG_LINE), key=lambda line: line.y)
        long_lines.extend(lines)
        lefts.update(round(line.x) for line in lines)
        for top, bottom in zip(lines, lines[1:]):
            gap = bottom.y - top.y
            if 0 < gap < 40:
                gaps[round(gap, 1)] += 1
    body_size = float(sizes.most_common(1)[0][0]) if sizes else 10.0
    spacing = float(gaps.most_common(1)[0][0]) if gaps else round(body_size * 1.3)
    return Typography(
        body_size=body_size,
        spacing=max(spacing, body_size),
        margin_left=float(min(lefts, default=0.0)),
        margin_right=float(max((line.right for line in long_lines), default=612.0)),
        band_top=float(min((line.y for line in long_lines), default=0.0)),
        band_bottom=float(max((line.bottom for line in long_lines), default=792.0)),
    )


def _is_margin(page: Page, line: Line, typography: Typography) -> bool:
    """Marginal means near an edge, short, and clear of any body line."""
    zone = MARGIN_ZONE * page.height
    if not (line.y < zone or line.bottom > page.height - zone) or len(line.text) > LONG_LINE:
        return False
    if any(other is not line and abs(other.y - line.y) < line.h for other in page.lines):
        return False
    return not _touches_body(page, line)


def _touches_body(page: Page, line: Line) -> bool:
    reach = TOUCH_FACTOR * max(line.h, 1.0)
    for other in page.lines:
        if other is line or len(other.text) <= LONG_LINE:
            continue
        if 0 <= line.y - other.bottom < reach or 0 <= other.y - line.bottom < reach:
            return True
    return False


def _slot_key(page: Page, line: Line, body_size: float) -> tuple:
    numeric = is_number(line.text.strip()) or roman_value(line.text.strip()) is not None
    return (
        "top" if line.y < page.height * 0.5 else "bottom",
        round(line.x / max(page.width, 1.0) / SLOT_X_TOLERANCE),
        round(line.size / max(body_size, 1.0) / SLOT_SIZE_TOLERANCE),
        line.bold,
        line.italic,
        line.text.strip().lower() if numeric else "",
    )


def _slots(doc: Document) -> dict[tuple, dict]:
    """Fill counts per slot, grouped by side, position and style."""
    pages = [page for page in doc.pages if page.kind not in SKIP_KINDS]
    if not pages:
        return {}
    groups: dict[tuple, list[tuple[Page, Line]]] = {}
    for page in pages:
        for line in page.lines:
            if _is_margin(page, line, doc.typography):
                groups.setdefault(_slot_key(page, line, doc.typography.body_size), []).append((page, line))
    slots: dict[tuple, dict] = {}
    for key, members in groups.items():
        numeric = all(label_value(line.text.strip()) is not None for _, line in members)
        slots[key] = {
            "coverage": len({page.number for page, _ in members}) / len(pages),
            "max_size": max(line.size for _, line in members),
            "numeric": numeric,
            "sequence": _sequence(members) if numeric else False,
        }
    return slots


def _sequence(members: list[tuple[Page, Line]]) -> bool:
    """True when the slot's values step one per page, which means page numbers."""
    if len(members) < MIN_SLOT_PAGES:
        return False
    ordered = sorted(members, key=lambda member: member[0].number)
    values = [label_value(line.text.strip()) for _, line in ordered]
    steps = Counter(b - a for a, b in zip(values, values[1:]))
    if not steps:
        return False
    common, count = steps.most_common(1)[0]
    return count >= (len(steps) + 1) // 2 and abs(common) <= 3


def _role(doc: Document, page: Page, line: Line, slots: dict[tuple, dict]) -> str:
    if not _is_margin(page, line, doc.typography):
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
