"""Stage 4: read the pages as prose.

Page blocks become typed blocks: headings, paragraphs, verse, figures.
Headings are ranked by size relative to the measured body size, so a 9pt journal
and a 13pt paperback come out the same. Paragraph breaks come from the measured
indent and leading. Furniture is dropped here; its labels already went to the
pagination map. A sentence split by a page break is sewn back together.
"""

from collections import Counter
from dataclasses import dataclass, field

from .pages import FOLIO, HEADER


@dataclass
class Node:
    type: str
    text: str = ""
    page: int = -1
    kind: str = ""
    level: int = 0
    label: str = ""
    asset: str = ""
    lines: list = field(default_factory=list)

    def to_dict(self):
        out = {"type": self.type, "page": self.page}
        if self.text:
            out["text"] = self.text
        if self.label:
            out["label"] = self.label
        if self.level:
            out["level"] = self.level
        if self.kind:
            out["kind"] = self.kind
        if self.asset:
            out["asset"] = self.asset
        if self.lines:
            out["lines"] = self.lines
        return out


def read(pages, metrics, source_pages):
    """Return one list of nodes per page, in reading order."""
    ranks = _heading_ranks(pages, metrics)
    column_right = _column_right(pages, metrics)
    figures = {page.index: page.images for page in source_pages}
    result = []
    for page in pages:
        text_blocks = [block for block in page.blocks if block.furniture is None]
        divider_page = len(text_blocks) == 1 and _is_divider(text_blocks[0], metrics)
        nodes = []
        for block in page.blocks:
            if block.furniture == FOLIO:
                nodes.append(Node("folio", page=page.index, label=block.label))
            elif block.furniture == HEADER:
                continue
            elif divider_page:
                nodes.append(Node("heading", text=block.text, page=page.index, level=1))
            elif block.size in ranks and _looks_like_heading(block, metrics):
                nodes.append(Node("heading", text=block.text, page=page.index,
                                  level=ranks[block.size]))
            else:
                nodes.extend(_split(block, metrics, column_right))
        for image in figures.get(page.index, []):
            nodes.append(Node("figure", page=page.index, asset=image.asset, kind="raster"))
        result.append(nodes)
    return _sew(result)


def _heading_ranks(pages, metrics):
    """Body size is level 0. Each larger size cluster, biggest first, gets 1, 2, 3."""
    body = metrics["body_size"]
    sizes = sorted({block.size for page in pages for block in page.blocks
                    if block.furniture is None and block.size > body * 1.05},
                   reverse=True)
    return {size: rank for rank, size in enumerate(sizes[:3], start=1)}


def _looks_like_heading(block, metrics):
    """Short, sits on its own line, and is not running prose."""
    text = block.text.strip()
    if len(text) > 160:
        return False
    if text.endswith((".", ",", ";", ":")) and not text.isupper():
        return False
    if len(block.lines) == 1:
        return len(text.split()) <= 12
    if block.bold:
        return True
    return text.isupper() and len(text) <= 60


def _is_divider(block, metrics):
    """A page holding one short block set larger than body text: APPENDIX, Part One."""
    if block.size <= metrics["body_size"] * 1.05 or len(block.text) > 120:
        return False
    return len(block.text.split()) <= 8


def _column_right(pages, metrics):
    """Right edge that full body lines reach, measured across the book."""
    edges = Counter(round(block.x1) for page in pages for block in page.blocks
                    if block.furniture is None and len(block.lines) >= 2
                    and abs(block.size - metrics["body_size"]) < 0.3)
    if not edges:
        return 0.0
    return edges.most_common(1)[0][0]


def _split(block, metrics, column_right):
    """Split one page block into paragraphs and verse."""
    nodes = []
    for group in _groups(block):
        if _is_verse(group, metrics, column_right):
            nodes.append(Node("verse", page=block.page,
                              lines=[line.text for line in group]))
            continue
        for paragraph in _paragraphs(group, metrics, column_right):
            text = _join([line.text for line in paragraph])
            if text:
                nodes.append(Node("p", text=text, page=block.page))
    return nodes


def _groups(block):
    """Lines of similar size, with words that share one baseline stitched first."""
    groups = []
    for line in _stitch(block.lines):
        if groups and abs(groups[-1][-1].size - line.size) <= line.size * 0.1:
            groups[-1].append(line)
        else:
            groups.append([line])
    return groups


def _stitch(lines):
    """Words on one baseline arrive as separate lines. Put them back in order."""
    rows = {}
    for line in lines:
        key = round(line.y0, 1)
        rows.setdefault(key, []).append(line)
    stitched = []
    for key in sorted(rows):
        parts = sorted(rows[key], key=lambda line: line.x0)
        if len(parts) == 1:
            stitched.append(parts[0])
            continue
        merged = parts[0]
        merged.text = " ".join(part.text for part in parts)
        merged.bbox = (min(part.x0 for part in parts), min(part.y0 for part in parts),
                       max(part.x1 for part in parts), max(part.bbox[3] for part in parts))
        stitched.append(merged)
    return stitched


def _is_verse(group, metrics, column_right):
    """Verse is short lines set narrower than the column.

    Every line breaks well before the column edge and the whole stanza is narrow.
    A single short line, such as the end of a paragraph, is not verse. Prose that
    only looks narrow is still prose: a fixed left edge, a line ending in a
    hyphen, or a short line followed by a long one with no extra spacing.
    """
    if len(group) < 2 or not column_right:
        return False
    left = min(line.x0 for line in group)
    if any(len(line.text) > 70 for line in group):
        return False
    if any(line.x0 == left and line.x1 > column_right - 40 for line in group):
        return False
    width = max(line.x1 for line in group) - left
    short = sum(len(line.text) < 55 for line in group)
    if width >= (column_right - left) * 0.7 or short * 2 < len(group):
        return False
    if len({round(line.x0, 1) for line in group}) == 1:
        return False
    if any(line.text.endswith("-") for line in group):
        return False
    return not _sentence_continues(group, metrics)


def _sentence_continues(group, metrics):
    """A narrow line, then a long one, spaced as prose: the line just ran out."""
    for position in range(1, len(group) - 1):
        narrow = len(group[position].text) < 40
        resumes = len(group[position + 1].text) > 45
        if not (narrow and resumes):
            continue
        gap = group[position + 1].y0 - group[position].bbox[3]
        if gap <= metrics["body_size"]:
            return True
    return False


def _paragraphs(group, metrics, column_right):
    """Break where a new paragraph visibly starts.

    An indented first line starts one. So does a line that stops well short of
    the column edge with ordinary spacing after it, which is how hanging indents
    in notes and references work. A wider gap than the line spacing also starts
    one, which covers books that set paragraphs apart with space instead of
    indentation.
    """
    indent = metrics["indent"]
    leading = metrics["leading"]
    left = min(line.x0 for line in group)
    paragraphs = [[group[0]]]
    for previous, current in zip(group, group[1:]):
        starts = indent > 0 and current.x0 - left >= indent * 0.5
        gap = current.y0 - previous.y0
        wide_gap = gap > leading * 1.5
        short_end = column_right and previous.x1 < column_right - leading * 2 \
            and gap <= leading * 1.4
        if starts or wide_gap or short_end:
            paragraphs.append([current])
        else:
            paragraphs[-1].append(current)
    return paragraphs


def _join(parts):
    """Join lines. A trailing hyphen merges when a word was split at the line end.

    Lowercase text after a hyphen continues the word, so "splendid- ly" becomes
    "splendidly". Capitalized compounds also continue: West-End and the
    Attribution-NonCommercial-ShareAlike license. A phrase that ended on a
    compound keeps its hyphen and the next line starts a new word.
    """
    text = " ".join(parts)
    text = _merge_split_words(text)
    return " ".join(text.split())


def _merge_split_words(text):
    """Drop the hyphen where it split a word, keep it where a word ended."""
    for space in reversed([index for index, char in enumerate(text) if char == " "]):
        if space < 2 or text[space - 1] != "-" or not text[space - 2].isalpha():
            continue
        left, right = text[:space], text[space + 1:]
        if _split_at_hyphen(left, right):
            text = left[:-1] + right
    return text


def _split_at_hyphen(text, part):
    """Lowercase or capitalized text continues the word. Anything else starts a new one.

    "splendid- ly", "West- End" and "Attribution- NonCommercial" are split
    words. "rose- White" is a finished compound followed by a new sentence.
    """
    if not part or not text.endswith("-"):
        return False
    if _ends_on_complete_compound(text):
        return False
    return _continues(text, part)


def _ends_on_complete_compound(text):
    """A word that already carries a hyphen keeps it: "rose-red" ends finished."""
    word = text.rsplit(" ", 1)[-1]
    if len(word) < 2:
        return False
    return "-" in word[:len(word) - 1]


def _continues(text, part):
    """Lowercase continues any word. A capital continues a capitalized compound."""
    if part[0].islower():
        return True
    head = text[:-1]
    return head[head.rfind(" ") + 1:][:1].isupper()


def _sew(pages):
    """Join text split by a page break: a sentence continuing onto the next page.

    Furniture is skipped on both sides, so a page number at the head of a page
    never stops the search for the paragraph that actually continues the text.
    """
    for previous_page, page in zip(pages, pages[1:]):
        previous = _last_text(previous_page)
        current = _first_text(page)
        if previous and current and _running_together(previous, current):
            previous.text = _join([previous.text, current.text])
            page.remove(current)
    return pages


def _running_together(previous, current):
    """A paragraph that stops without ending its sentence, and lowercase text after it."""
    if previous.type != "p" or current.type != "p":
        return False
    text = previous.text.rstrip()
    if len(text) < 40 or text[-1] in ".!?\"”’":
        return False
    return current.text[:1].islower()


def _last_text(nodes):
    for node in reversed(nodes):
        if node.type == "p":
            return node
        if node.type in ("heading", "verse", "figure"):
            return None
    return None


def _first_text(nodes):
    for node in nodes:
        if node.type == "p":
            return node
        if node.type in ("heading", "verse", "figure"):
            return None
    return None
