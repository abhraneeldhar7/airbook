"""Stage 2: decide what kind of page each one is.

Every later stage reads `page.kind`, so this is the one place that answers
"is this a cover, a title page, a contents page, a scan or body text".

Signals are structural. Which content matters to a reader is a separate,
later decision, so no page is dropped here unless it is structurally empty.
"""

from __future__ import annotations

from .measure import alnum, digit_ratio, normalize, roman_value, words
from .model import Document, Page

BLANK_PHRASE = ("intentionally left blank", "this page has been left blank", "blank page")
COVER_IMAGE_COVERAGE = 0.55
COVER_MAX_WORDS = 30
TITLE_MAX_WORDS = 45
TITLE_MAX_PAGE = 4
COPYRIGHT_MAX_PAGE_RATIO = 0.12
COPYRIGHT_MAX_WORDS = 400
COPYRIGHT_SIGNALS = (
    "isbn",
    "all rights reserved",
    "published by",
    "copyright",
    "©",
    "printed in",
    "no part of this publication",
    "http://",
    "https://",
    "www.",
)
TOC_MIN_ENTRIES = 5
TOC_ENTRY_RATIO = 0.5
TOC_PAGE_RATIO = 0.4
LONG_LINE = 60
BODY_LINES = 6


def run(doc: Document) -> None:
    total = len(doc.pages)
    for page in doc.pages:
        page.kind = _kind(doc, page, total)
        if page.kind in ("cover", "scan"):
            page.source = "scan"


def _kind(doc: Document, page: Page, total: int) -> str:
    text = _text(page)
    count = len(words(text))
    if _is_blank(page, text, count):
        return "blank"
    if page.number <= 2 and _is_cover(page, count):
        return "cover"
    if page.number <= TITLE_MAX_PAGE and _is_title(doc, page, text, count):
        return "title"
    if page.number <= max(3, int(total * COPYRIGHT_MAX_PAGE_RATIO)) and _is_copyright(text, count):
        return "copyright"
    if page.number <= max(3, int(total * TOC_PAGE_RATIO)) and _is_toc(page):
        return "toc"
    if page.needs_ocr and not _has_body_run(page):
        return "scan"
    return "content"


def _text(page: Page) -> str:
    return normalize(" ".join(line.text for line in page.lines))


def _is_blank(page: Page, text: str, count: int) -> bool:
    lowered = text.lower()
    if count <= 12 and any(phrase in lowered for phrase in BLANK_PHRASE):
        return True
    if not page.lines and page.content_bounds is None:
        return True
    if count <= 1 and not page.image_ids and not page.full_page_image and page.text_coverage < 0.002:
        return True
    return False


def _is_cover(page: Page, count: int) -> bool:
    if page.full_page_image:
        return True
    return page.image_coverage >= COVER_IMAGE_COVERAGE and count <= COVER_MAX_WORDS


def _is_title(doc: Document, page: Page, text: str, count: int) -> bool:
    if not text or count > TITLE_MAX_WORDS:
        return False
    if _has_body_run(page):
        return False
    if count <= 4:
        return True
    return _identity_overlap(doc, text) >= 0.5


def _identity_overlap(doc: Document, text: str) -> float:
    blob = alnum(text)
    names = words(doc.identity.title) + words(doc.identity.author)
    tokens = [alnum(word) for word in names if len(alnum(word)) >= 3]
    if not tokens or not blob:
        return 0.0
    return sum(1 for token in tokens if token in blob) / len(tokens)


def _has_body_run(page: Page) -> bool:
    if len(page.lines) < BODY_LINES:
        return False
    sizes = sorted(line.size for line in page.lines)
    body = sizes[len(sizes) // 2]
    long_lines = [line for line in page.lines if len(line.text) > LONG_LINE and abs(line.size - body) < 1.0]
    return len(long_lines) >= BODY_LINES


def _is_copyright(text: str, count: int) -> bool:
    if not text or count > COPYRIGHT_MAX_WORDS:
        return False
    lowered = text.lower()
    hits = sum(1 for signal in COPYRIGHT_SIGNALS if signal in lowered)
    return hits >= 2 or (hits == 1 and digit_ratio(text) > 0.08)


def _is_toc(page: Page) -> bool:
    if len(page.lines) < TOC_MIN_ENTRIES:
        return False
    entries = sum(1 for line in page.lines if _trailing_number(line.text))
    return entries / len(page.lines) >= TOC_ENTRY_RATIO


def _trailing_number(text: str) -> bool:
    stripped = text.strip()
    if "...." in stripped:
        return not stripped.endswith(".")
    tail = stripped.rsplit(" ", 1)[-1]
    return tail.isdigit() or roman_value(tail) is not None
