"""Stage 1: PDF to evidence. Pages, lines, images, outline, page labels.

No interpretation happens here. Everything is what the page says, where it says it.
"""

from dataclasses import dataclass, field

import pymupdf

from .text import clean


class UnsupportedPDF(Exception):
    """The file is outside scope."""


BOLD_FLAG = 16


@dataclass
class Span:
    text: str
    size: float
    bold: bool
    italic: bool
    bbox: tuple


@dataclass
class Line:
    page: int
    bbox: tuple
    baseline: float
    spans: list
    size: float
    bold: bool
    text: str = ""
    italic: bool = False

    def __post_init__(self):
        self.text = clean("".join(span.text for span in self.spans))
        self.italic = any(span.italic for span in self.spans)

    @property
    def x0(self):
        return self.bbox[0]

    @property
    def x1(self):
        return self.bbox[2]

    @property
    def y0(self):
        return self.bbox[1]

    @property
    def height(self):
        return self.bbox[3] - self.bbox[1]


@dataclass
class Image:
    page: int
    bbox: tuple
    asset: str = ""
    caption: str = ""


@dataclass
class Page:
    index: int
    width: float
    height: float
    lines: list = field(default_factory=list)
    images: list = field(default_factory=list)


@dataclass
class OutlineEntry:
    level: int
    title: str
    page: int


@dataclass
class Document:
    path: str
    page_count: int
    pages: list
    outline: list
    page_labels: dict
    meta: dict

    def lines(self):
        for page in self.pages:
            yield from page.lines


def page_labels(doc):
    """Map page index to label, for example {0: 'i', 18: '1'}. Empty when absent."""
    labels = doc.get_page_labels()
    if not labels:
        return {}
    result = {}
    for num, first, style, prefix in labels:
        text = pymupdf.get_pagelabel(style, num, prefix) if style else prefix
        if text.strip():
            result[first] = text.strip()
    return result


def outline(doc):
    entries = []
    for level, title, page in doc.get_toc():
        if page > 0:
            entries.append(OutlineEntry(level, clean(title), page - 1))
    return entries


def open_pdf(path):
    doc = pymupdf.open(path)
    if doc.is_encrypted:
        raise UnsupportedPDF("encrypted PDFs are not supported")
    if not doc.is_pdf:
        raise UnsupportedPDF("not a PDF")
    return doc


def extract(path):
    doc = open_pdf(path)
    try:
        pages = [_page(doc, index) for index in range(doc.page_count)]
        meta = {key: clean(str(value)) for key, value in (doc.metadata or {}).items() if value}
        return Document(
            path=str(path),
            page_count=doc.page_count,
            pages=pages,
            outline=outline(doc),
            page_labels=page_labels(doc),
            meta=meta,
        )
    finally:
        doc.close()


def _page(doc, index):
    page = doc[index]
    rect = page.rect
    result = Page(index=index, width=round(rect.width, 1), height=round(rect.height, 1))

    for block in page.get_text("dict", sort=True)["blocks"]:
        if block.get("type") != 0:
            continue
        for raw in block["lines"]:
            spans = [
                Span(
                    text=span["text"],
                    size=round(span["size"], 1),
                    bold=bool(span["flags"] & BOLD_FLAG),
                    italic=bool(span["flags"] & 2),
                    bbox=tuple(round(v, 1) for v in span["bbox"]),
                )
                for span in raw["spans"]
                if span["text"].strip()
            ]
            if not spans:
                continue
            line = Line(
                page=index,
                bbox=tuple(round(v, 1) for v in raw["bbox"]),
                baseline=round(raw["spans"][0]["origin"][1], 1),
                spans=spans,
                size=max(span.size for span in spans),
                bold=all(span.bold for span in spans),
            )
            if line.text:
                result.lines.append(line)

    for image in page.get_image_info():
        result.images.append(Image(index, tuple(round(v, 1) for v in image["bbox"])))

    return result
