"""Stage 3: rebuild each page.

Lines become ordered blocks. Running heads and folios are marked, never deleted:
folios also give us the printed page labels. Furniture is anything set in the
margin away from the text, which repeats across pages or reads as a page number.
Nothing here decides meaning.
"""

import re
from dataclasses import dataclass, field

FOLIO_PATTERN = re.compile(r"^[\s|·\-–—]*([ivxlcdm]+|\d{1,4})[\s|·\-–—]*$", re.I)

HEADER, FOLIO = "header", "folio"


@dataclass
class Block:
    page: int
    bbox: tuple
    lines: list
    furniture: str = None
    label: str = None

    @property
    def text(self):
        return " ".join(line.text for line in self.lines)

    @property
    def size(self):
        return max(line.size for line in self.lines)

    @property
    def bold(self):
        return sum(line.bold for line in self.lines) * 2 > len(self.lines)

    @property
    def x0(self):
        return min(line.x0 for line in self.lines)

    @property
    def x1(self):
        return max(line.x1 for line in self.lines)


@dataclass
class PageBlocks:
    index: int
    width: float
    height: float
    blocks: list = field(default_factory=list)


def rebuild(document, metrics):
    pages = [_page(document.pages[index], metrics)
             for index in range(len(document.pages))]
    _mark_furniture(pages, metrics)
    return pages, _label_map(pages, document)


def _page(page, metrics):
    """Group lines into blocks, on the column they are set in, top to bottom.

    A line joins the block above it when the gap is normal spacing, both share
    the same column horizontally, and nothing lies between them. Words on one
    baseline are stitched back into that line in stage 4.
    """
    lines = [line for line in page.lines if line.text.strip()]
    if metrics["columns"] > 1:
        lines = _column_order(lines, page.width)
    lines.sort(key=lambda line: (line.y0, line.x0))
    blocks = []
    for line in lines:
        placed = False
        for block in reversed(blocks):
            if _continues(block, line, metrics):
                block.lines.append(line)
                block.bbox = (min(block.bbox[0], line.x0), min(block.bbox[1], line.y0),
                              max(block.bbox[2], line.x1), max(block.bbox[3], line.bbox[3]))
                placed = True
                break
        if not placed:
            blocks.append(Block(page=page.index, bbox=line.bbox, lines=[line]))
    return PageBlocks(page.index, page.width, page.height, blocks)


def _continues(block, line, metrics):
    """Directly under the line above it, in the same column, at normal spacing.

    The gap is measured baseline to baseline: line bounding boxes depend on the
    glyphs present, so they make a worse ruler than the text baseline.
    """
    nearest = max(block.lines, key=lambda previous: previous.y0)
    if abs(nearest.size - line.size) > line.size * 0.1:
        return False
    gap = line.y0 - nearest.y0
    if not 0 < gap <= metrics["leading"] * 1.4:
        return False
    overlap = min(nearest.x1, line.x1) - max(nearest.x0, line.x0)
    return overlap > min(nearest.x1 - nearest.x0, line.x1 - line.x0) * 0.3


def _column_order(lines, width):
    """Reorder only when the page really splits, keeping full width bands in place."""
    if not any(line.x1 - line.x0 < width * 0.7 for line in lines):
        return lines
    keyed = []
    for line in lines:
        if line.x1 - line.x0 >= width * 0.7:
            keyed.append((0, line.y0, line))
        else:
            keyed.append((1 + int(line.x0 > width / 2), line.y0, line))
    return [line for _, _, line in sorted(keyed, key=lambda item: (item[0], item[1]))]


def _mark_furniture(pages, metrics):
    """Margin lines that repeat, or are a page number, are furniture."""
    repetitions = {}
    for page in pages:
        if not page.blocks:
            continue
        body = [block for block in page.blocks if _is_body(block, page, metrics)]
        if not body:
            continue
        for block in page.blocks:
            if _in_margin(block, body, metrics):
                key = _signature(block.text)
                repetitions[key] = repetitions.get(key, 0) + 1

    threshold = max(3, len(pages) // 20)
    for page in pages:
        if not page.blocks:
            continue
        body = [block for block in page.blocks if _is_body(block, page, metrics)]
        if not body:
            continue
        for block in page.blocks:
            if not _in_margin(block, body, metrics):
                continue
            if len(block.lines) == 1 and FOLIO_PATTERN.match(block.text):
                block.furniture = FOLIO
                block.label = block.text
            elif repetitions.get(_signature(block.text), 0) >= threshold:
                block.furniture = HEADER


def _is_body(block, page, metrics):
    """Body is set at the common size and reaches into the page."""
    return abs(block.size - metrics["body_size"]) < 0.3 and block.x1 - block.x0 > page.width * 0.1


def _in_margin(block, body, metrics):
    """Far above the first body block, or far below the last one."""
    gap = metrics["folio_gap"]
    return block.bbox[3] < body[0].bbox[1] - gap or block.bbox[1] > body[-1].bbox[3] + gap


def _signature(text):
    return re.sub(r"\d+", "#", text.strip().lower())


def _label_map(pages, document):
    """Printed page label per PDF page index: the PDF's own labels, else recovered folios."""
    if document.page_labels:
        return dict(document.page_labels)
    labels = {}
    for page in pages:
        for block in page.blocks:
            if block.furniture == FOLIO and block.label:
                labels[page.index] = block.label
                break
    return labels
