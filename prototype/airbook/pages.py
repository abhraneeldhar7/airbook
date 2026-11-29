"""Stage 2: decide what kind of page each one is.

Every later stage reads `page.kind`, so this is the one place that answers
"is this a cover, a title page, a contents page, a scan or body text".

The order below is the policy: structural emptiness first, because a scanned
page can still be blank; then front matter; then body text; then the smaller
signals. A page is only ever called a scan when nothing else explains it.
"""

from __future__ import annotations

from .measure import alnum, digit_ratio, normalize, roman_value, words
from .model import Document, Page

BLANK_PHRASE = ("intentionally left blank", "this page has been left blank", "blank page")
COVER_IMAGE_COVERAGE = 0.55
COVER_MAX_WORDS = 30
TITLE_MAX_WORDS = 80
TITLE_MAX_PAGE = 4
IDENTITY_WEAK = 0.3
COPYRIGHT_MAX_PAGE_RATIO = 0.12
COPYRIGHT_MAX_WORDS = 800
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
RIGHTS_SIGNALS = ("isbn", "all rights reserved", "copyright", "©", "published by")
# A trademark page is set in normal paragraphs but is still an imprint
TRADEMARK_SIGNALS = ("trademark", "designations", "manufacturers and sellers", "all rights reserved")
TOC_MIN_LINES = 4
TOC_ENTRY_RATIO = 0.4
TOC_DOTTED_RATIO = 0.4
TOC_PAGE_RATIO = 0.6
CONTENTS_HEADINGS = ("contents", "table of contents")
SCAN_MAX_WORDS = 60
# A tail page of a chapter ends in a few lines of text, which is not a scan
MIN_SCAN_COVERAGE = 0.02
LONG_LINE = 60
BODY_LINES = 6
MIN_WORDS_PER_LINE = 8.0
DEDICATION_MAX_WORDS = 60
EPIGRAPH_MAX_WORDS = 110
# A dedication is a short sentence addressed to the reader, not an epigraph
DEDICATION_OPENERS = ("to ", "for ", "in memory of", "for my", "to my", "to all")


def run(doc: Document) -> None:
    total = len(doc.pages)
    for page in doc.pages:
        page.kind = _kind(doc, page, total)
        if page.kind == "cover":
            page.source = "scan"
    _drop_repeated_titles(doc)


def _drop_repeated_titles(doc: Document) -> None:
    """A title page printed twice is one title page. The first occurrence stands."""
    seen: set[str] = set()
    for page in doc.pages:
        if page.kind != "title":
            continue
        key = alnum(_text(page))
        if not key:
            continue
        if key in seen:
            page.kind = "front"
            continue
        seen.add(key)


def _kind(doc: Document, page: Page, total: int) -> str:
    text = _text(page)
    count = len(words(text))
    if _is_blank(page, text, count):
        return "blank"
    if page.number <= 2 and _is_cover(page, count):
        return "cover"
    # A title page that also carries rights and an ISBN is an imprint page
    if page.number <= 2 and _is_title(doc, page, text, count) and not _has_rights(text):
        return "title"
    if page.number <= 2 and _is_copyright(page, text, count):
        return "copyright"
    # Contents pages list what follows, so they are recognised before any body text
    if page.number <= max(3, int(total * TOC_PAGE_RATIO)) and _is_toc(page):
        return "toc"
    if page.number <= max(3, int(total * COPYRIGHT_MAX_PAGE_RATIO)) and _is_copyright(page, text, count):
        return "copyright"
    if _is_body(page):
        return "content"
    if page.number <= TITLE_MAX_PAGE and _is_title(doc, page, text, count):
        return "title"
    if _is_dedication(text, count):
        return "dedication"
    if _is_epigraph(page, text, count):
        return "epigraph"
    if count <= SCAN_MAX_WORDS and page.needs_ocr and page.text_coverage < MIN_SCAN_COVERAGE:
        return "scan"
    return "content"


# ------------------------------------------------------------------ front matter


def _is_cover(page: Page, count: int) -> bool:
    """Artwork that fills the page. A small logo over a title does not count."""
    if page.full_page_image:
        return True
    return page.image_coverage >= COVER_IMAGE_COVERAGE and count <= COVER_MAX_WORDS


def _is_title(doc: Document, page: Page, text: str, count: int) -> bool:
    if not text or count > TITLE_MAX_WORDS or _has_rights(text):
        return False
    if count <= 4:
        return True
    # The rendered page is a second reader: its title is the imprint title plus subtitle
    overlap = max(_identity_overlap(doc, text), _identity_overlap(doc, page.ocr_text))
    return overlap >= IDENTITY_WEAK and _centered(page)


def _identity_overlap(doc: Document, text: str) -> float:
    """Share of title and author tokens that appear in the text, in any order."""
    blob = alnum(text)
    names = words(doc.identity.title) + words(doc.identity.author)
    tokens = [alnum(word) for word in names if len(alnum(word)) >= 3]
    if not tokens or not blob:
        return 0.0
    return sum(1 for token in tokens if token in blob) / len(tokens)


def _centered(page: Page) -> bool:
    """A title page sets its lines inside a narrower measure than the body."""
    lines = [line for line in page.lines if len(line.text) > 15]
    if not lines:
        return False
    left = min(line.x for line in lines)
    right = max(line.right for line in lines)
    return left > 0.12 * page.width and page.width - right > 0.12 * page.width


def _is_copyright(page: Page, text: str, count: int) -> bool:
    """An imprint page. Prose without legal signals is a chapter, not an imprint."""
    if not text or count > COPYRIGHT_MAX_WORDS:
        return False
    if _is_prose(page) and not _is_trademark_page(page):
        return False
    return _has_signals(text)


def _has_rights(text: str) -> bool:
    lowered = text.lower()
    return any(signal in lowered for signal in RIGHTS_SIGNALS)


def _is_trademark_page(page: Page) -> bool:
    """Long paragraphs that talk about rights and trademarks: an imprint, not a chapter."""
    lowered = " ".join(line.text.lower() for line in page.lines)
    return sum(1 for signal in TRADEMARK_SIGNALS if signal in lowered) >= 2


def _has_signals(text: str) -> bool:
    lowered = text.lower()
    hits = sum(1 for signal in COPYRIGHT_SIGNALS if signal in lowered)
    return hits >= 2 or (hits == 1 and digit_ratio(text) > 0.08)


def _is_toc(page: Page) -> bool:
    """Contents pages list entries. Some carry page numbers, some are plain lists.

    The heading word is only trusted as the first line, so a line such as
    "Pulling Everything Together 145" never makes a body page a contents page.
    """
    if len(page.lines) < TOC_MIN_LINES:
        return False
    head = page.lines[0].text.strip().lower()
    if len(head) <= 30 and any(head.startswith(name) for name in CONTENTS_HEADINGS):
        return True
    total = len(page.lines)
    if _dotted_lines(page) >= TOC_DOTTED_RATIO * total:
        return True
    entries = sum(1 for line in page.lines if _trailing_number(line.text))
    return entries / total >= TOC_ENTRY_RATIO


def _is_dedication(text: str, count: int) -> bool:
    lowered = text.lower()
    if not 0 < count <= DEDICATION_MAX_WORDS or '"' in text:
        return False
    return any(lowered.startswith(opener) for opener in DEDICATION_OPENERS)


def _is_epigraph(page: Page, text: str, count: int) -> bool:
    """A quoted passage opening a division: short, quoted, and not set as prose."""
    if not 4 <= count <= EPIGRAPH_MAX_WORDS:
        return False
    quoted = '"' in text or "“" in text or "”" in text or text.rstrip().endswith(('-', "—"))
    return quoted and _long_line_count(page) <= 2


# ------------------------------------------------------------------ body


def _is_body(page: Page) -> bool:
    """Real running text, measured by leading rather than by word count.

    Font tracking makes a sparse contents or title page look like a paragraph
    set, so a page only counts as prose when its lines are dense.
    """
    if page.full_page_image and _is_mostly_image(page):
        return False
    if _dotted_lines(page) >= TOC_DOTTED_RATIO * max(1, len(page.lines)):
        return False
    return _is_prose(page) and not _is_imprint(page)


def _is_prose(page: Page) -> bool:
    """Dense paragraphs: many long lines packed with words between line breaks."""
    long_lines = [line for line in page.lines if len(line.text) > LONG_LINE]
    if len(long_lines) < BODY_LINES or len(long_lines) < 0.4 * max(1, len(page.lines)):
        return False
    return sum(len(line.text.split()) for line in long_lines) / len(long_lines) >= MIN_WORDS_PER_LINE


def _is_imprint(page: Page) -> bool:
    """Many long lines in a crowded block with few short ones: an imprint, not prose."""
    long_lines = _long_line_count(page)
    return long_lines >= BODY_LINES and long_lines < 0.5 * max(1, len(page.lines))


def _long_line_count(page: Page) -> int:
    return sum(1 for line in page.lines if len(line.text) > LONG_LINE)


def _is_mostly_image(page: Page) -> bool:
    return (
        page.full_page_image
        or page.image_coverage >= COVER_IMAGE_COVERAGE
        or page.largest_image_coverage >= COVER_IMAGE_COVERAGE
    )


# ------------------------------------------------------------------ helpers


def _text(page: Page) -> str:
    return normalize(" ".join(line.text for line in page.lines))


def _is_blank(page: Page, text: str, count: int) -> bool:
    lowered = text.lower()
    if count <= 12 and any(phrase in lowered for phrase in BLANK_PHRASE):
        return True
    if not page.lines and page.content_bounds is None:
        return True
    return count <= 1 and not page.image_ids and not page.full_page_image and page.text_coverage < 0.002


def _dotted_lines(page: Page) -> int:
    return sum(1 for line in page.lines if "...." in line.text)


def _trailing_number(text: str) -> bool:
    stripped = text.strip()
    tail = stripped.rsplit(" ", 1)[-1].strip(".")
    return (tail.isdigit() or roman_value(tail) is not None) and any(char.isalpha() for char in stripped)
