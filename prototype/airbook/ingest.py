"""Stage 1: parse pages with liteparse and reduce them to lines.

This is the only stage that costs real time. Everything after it works on the
saved document, so tuning never pays for OCR twice.

OCR policy: liteparse runs OCR on its own per page verdict. Pages it would not
read on its own, such as a title strip inside an image on an otherwise native
page, get one extra pass with OCR and are kept only when that read is better.
`auto` compares both, `always` keeps OCR, `never` disables it.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from liteparse import LiteParse

from .measure import alpha_ratio, join_words, normalize
from .model import Block, Document, Facts, Image, Line, Page, Row

DPI = 200
LINE_Y_TOLERANCE = 3.0
WORD_GAP_RATIO = 0.15
ROW_GAP_FLOOR = 8.0
ROW_GAP_FACTOR = 3.0
MIN_NATIVE_ALPHA = 0.85
MIN_NATIVE_CHARS = 40
MIN_OCR_ALPHA = 0.75
MIN_OCR_CHARS = 12
MIN_OCR_CONFIDENCE = 0.8
ARTWORK_CONFIDENCE = 0.85
SHORT_FRAGMENT_WORDS = 2
MEANINGFUL_CHARS = 4
CACHE_DIR = ".airbook-cache"
BOLD_HINTS = ("bold", "black", "heavy", "semibold", "demibold")
ITALIC_HINTS = ("italic", "oblique")
MONO_HINTS = ("mono", "courier", "consolas", "menlo", "code")
MATH_HINTS = ("math", "symbol", "cmsy", "cmmi", "mtmi")


def parse_pdf(path: str | Path, ocr: str = "auto") -> Document:
    path = Path(path)
    primary = _parser(ocr == "always").parse(str(path))
    doc = _document(path, primary)
    if ocr == "always":
        return doc
    retry = [page.number for page in doc.pages if page.needs_ocr]
    if not retry:
        return doc
    read = _ocr_pass(path, doc, retry)
    if read:
        doc.manifest["ocr_pages"] = read
    return doc


def _parser(ocr: bool, target: str | None = None) -> LiteParse:
    return LiteParse(
        ocr_enabled=ocr,
        continue_on_page_error=True,
        ocr_failure_fatal=False,
        extract_blocks=True,
        extract_images=True,
        extract_text_metadata=True,
        include_complexity=True,
        extract_content_bounds=True,
        target_pages=target,
        dpi=DPI,
        quiet=True,
    )


def _ocr_pass(path: Path, doc: Document, pages: list[int]) -> list[int]:
    """Read the given pages with OCR on and keep it where it reads better."""
    result = _parser(True, target=_ranges(pages)).parse(str(path))
    changed: list[int] = []
    for parsed in result.pages:
        page = _page(doc, parsed.page_num)
        if page is None or parsed.page_num not in pages:
            continue
        ocr_lines = [line for line in _lines(page.number, parsed.text_items) if line.is_ocr]
        if not ocr_lines:
            continue
        page.ocr_text = normalize(" ".join(line.text for line in ocr_lines))
        native = normalize(" ".join(line.text for line in page.lines))
        read = page.ocr_text
        if not _better(read, native):
            continue
        page.source = "mixed" if native else "scan"
        page.lines = sorted(ocr_lines, key=lambda line: (line.y, line.x))
        changed.append(page.number)
    return changed


def _better(read: str, native: str) -> bool:
    if len(read) < MIN_OCR_CHARS or alpha_ratio(read) < MIN_OCR_ALPHA:
        return False
    return not (alpha_ratio(native) >= MIN_NATIVE_ALPHA and len(native) >= MIN_NATIVE_CHARS)


def _page(doc: Document, number: int) -> Page | None:
    return next((page for page in doc.pages if page.number == number), None)


def _ranges(numbers: list[int]) -> str:
    parts: list[str] = []
    start = previous = numbers[0]
    for number in numbers[1:]:
        if number == previous + 1:
            previous = number
            continue
        parts.append(f"{start}-{previous}" if previous > start else str(start))
        start = previous = number
    parts.append(f"{start}-{previous}" if previous > start else str(start))
    return ",".join(parts)


def _document(path: Path, result) -> Document:
    from .probe import probe

    pages: list[Page] = []
    for parsed in result.pages:
        page = Page(
            number=parsed.page_num,
            width=float(parsed.width),
            height=float(parsed.height),
            label=parsed.page_label,
            content_bounds=_bounds(parsed.content_bounds),
        )
        complexity = parsed.complexity
        if complexity is not None:
            page.text_coverage = float(complexity.text_coverage or 0.0)
            page.image_coverage = float(complexity.image_coverage or 0.0)
            page.largest_image_coverage = float(complexity.largest_image_coverage or 0.0)
            page.full_page_image = bool(complexity.full_page_image)
            page.is_garbled = bool(complexity.is_garbled)
            page.needs_ocr = bool(complexity.needs_ocr)
            page.reasons = list(complexity.reasons or [])
            if complexity.layout is not None:
                page.column_count = int(complexity.layout.column_count or 1)
                page.figure_coverage = float(complexity.layout.figure_coverage or 0.0)
        page.lines = _lines(page.number, parsed.text_items)
        if page.lines and all(line.is_ocr for line in page.lines):
            page.source = "scan"
        pages.append(page)

    store = _store(path)
    images = _images(result, pages, store)
    doc = Document(source=str(path), facts=probe(path), pages=pages, images=images)
    doc.manifest = {
        "engine": "liteparse",
        "ocr": "tesseract",
        "page_errors": [error.message for error in result.page_errors],
    }
    doc.parser_blocks = _parser_blocks(result)
    return doc


def _store(path: Path) -> Path:
    digest = hashlib.sha256(str(path.resolve()).encode("utf-8")).hexdigest()[:16]
    return path.parent / CACHE_DIR / f"{digest}-images"


def _parser_blocks(result) -> dict[int, list[dict]]:
    """Tables and figure rects from liteparse, per page.

    Only these two are trusted from the parser. Its paragraph and heading
    guesses are not, because they mislabel styled body text.
    """
    pages: dict[int, list[dict]] = {}
    for parsed in result.pages:
        for block in parsed.blocks or []:
            if not block.bbox:
                continue
            entry = {"x": block.bbox.x, "y": block.bbox.y, "w": block.bbox.width, "h": block.bbox.height}
            if block.kind == "table" and block.rows:
                pages.setdefault(parsed.page_num, []).append(
                    {**entry, "kind": "table", "rows": [[cell.text.strip() for cell in row] for row in block.rows]}
                )
            elif block.kind == "figure":
                pages.setdefault(parsed.page_num, []).append({**entry, "kind": "figure"})
    return pages


def _images(result, pages: list[Page], directory: Path) -> dict[str, Image]:
    """Hash every embedded image and save its bytes, keyed by liteparse id."""
    images: dict[str, Image] = {}
    directory.mkdir(parents=True, exist_ok=True)
    for raw in result.images:
        data = raw.bytes or b""
        file = None
        if data:
            target = directory / f"{raw.id.replace('/', '_')}.{raw.format or 'bin'}"
            target.write_bytes(data)
            file = str(target)
        image = Image(
            id=raw.id,
            page=int(raw.page),
            x=float(raw.bbox.x),
            y=float(raw.bbox.y),
            w=float(raw.bbox.width),
            h=float(raw.bbox.height),
            width=int(raw.width),
            height=int(raw.height),
            format=raw.format,
            sha=hashlib.sha256(data).hexdigest()[:16],
            file=file,
            duplicate_of=raw.duplicate_of,
        )
        images[image.id] = image
        if 1 <= image.page <= len(pages):
            pages[image.page - 1].image_ids.append(image.id)
    return images


def _lines(number: int, items) -> list[Line]:
    """Group text items into lines by baseline, then split rows on wide gaps."""
    entries = [item for item in items if normalize(item.text)]
    entries.sort(key=lambda item: (round(item.y, 1), item.x))
    groups: list[list] = []
    for item in entries:
        if groups and abs(item.y - groups[-1][0].y) <= LINE_Y_TOLERANCE:
            groups[-1].append(item)
        else:
            groups.append([item])
    lines: list[Line] = []
    for group in groups:
        group.sort(key=lambda item: item.x)
        for run in _split_runs(group):
            line = _make_line(number, run)
            if line.text:
                lines.append(line)
    lines.sort(key=lambda line: (line.y, line.x))
    return lines


def _split_runs(group: list) -> list[list]:
    if len(group) < 2:
        return [group]
    gaps = sorted(
        item.x - (left.x + left.width)
        for left, item in zip(group, group[1:])
        if item.x - (left.x + left.width) > 0
    )
    if not gaps:
        return [group]
    threshold = max(ROW_GAP_FLOOR, ROW_GAP_FACTOR * gaps[len(gaps) // 2])
    runs: list[list] = [[group[0]]]
    for left, right in zip(group, group[1:]):
        if right.x - (left.x + left.width) > threshold:
            runs.append([right])
        else:
            runs[-1].append(right)
    return runs


def _make_line(number: int, run: list) -> Line:
    text = normalize(_join(run))
    size = _line_size(run)
    names = " ".join((item.font_name or "").lower() for item in run)
    weights = [item.font_weight for item in run if item.font_weight]
    bold = any(hint in names for hint in BOLD_HINTS) or (
        bool(weights) and sum(weights) / len(weights) >= 600
    )
    scored = [item for item in run if item.confidence is not None]
    confidence = (
        round(sum(float(item.confidence) for item in scored) / len(scored), 3) if scored else None
    )
    # Low confidence reading of a short fragment is not text a reader can use,
    # so it is dropped before it can reach the book
    if confidence is not None and confidence < MIN_OCR_CONFIDENCE and len(text.split()) <= SHORT_FRAGMENT_WORDS:
        text = ""
    # OCR on artwork reads noise, so a page that is mostly picture keeps only
    # confident readings and titles
    if confidence is not None and confidence < ARTWORK_CONFIDENCE and not _meaningful(text):
        text = ""
    return Line(
        page=number,
        text=text,
        x=float(run[0].x),
        y=float(min(item.y for item in run)),
        w=float(max(item.x + item.width for item in run) - run[0].x),
        h=size,
        size=size,
        bold=bold,
        italic=any(hint in names for hint in ITALIC_HINTS),
        mono=any(hint in names for hint in MONO_HINTS),
        math=any(hint in names for hint in MATH_HINTS),
        is_ocr=bool(scored),
        ocr_confidence=confidence,
    )


def _meaningful(text: str) -> bool:
    """True when the text could be a real word or title, not OCR noise."""
    return len([c for c in text if c.isalpha()]) >= MEANINGFUL_CHARS


def _line_size(run: list) -> float:
    """Character weighted glyph height for one line.

    A single stray character drawn larger must not make a folio look like a
    heading, so the height is weighted by how much text sits at each size.
    """
    weights: dict[float, int] = {}
    for item in run:
        height = float(item.font_height or item.height or 0.0)
        if height > 0:
            weights[height] = weights.get(height, 0) + len(item.text)
    if not weights:
        return 0.0
    return max(weights.items(), key=lambda entry: entry[1])[0]


def _join(run: list) -> str:
    """Concatenate the items of one line, and restore a space where one was swallowed.

    liteparse only emits a space when the gap is wide enough, so tightly kerned
    typesetting, common in cover titles, produces "briefhistory". Two word sized
    fragments meeting seam to seam get their space back; short ones do not.
    """
    parts: list[str] = []
    previous_end = None
    for item in run:
        gap = None if previous_end is None else item.x - previous_end
        if gap is not None and gap > WORD_GAP_RATIO * (item.font_height or item.height or 10.0):
            parts.append(" ")
        elif gap is not None:
            parts[-1] = join_words(parts[-1], "")
        parts.append(item.text)
        previous_end = item.x + item.width
    return "".join(parts)


def _bounds(value) -> tuple[float, float, float, float] | None:
    if not value:
        return None
    return tuple(float(part) for part in value)


def attach_blocks(doc: Document) -> None:
    """Make parser tables and figures real blocks before the other stages run."""
    for page in doc.pages:
        for entry in doc.parser_blocks.get(page.number, []):
            block = Block(
                id=f"p{page.number}x{len(doc.blocks)}",
                page=page.number,
                kind=entry["kind"],
                text=" ".join(" ".join(row) for row in entry.get("rows", [])),
                x=entry["x"],
                y=entry["y"],
                w=entry["w"],
                h=entry["h"],
                rows=[Row(cells=row) for row in entry.get("rows", [])],
            )
            doc.blocks.append(block)


# --------------------------------------------------------------------------- cache


def dump(doc: Document, directory: str | Path) -> None:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    payload = {
        "source": doc.source,
        "facts": _fields(doc.facts, Facts),
        "pages": [_fields(page, Page) | {"lines": [_fields(line, Line) for line in page.lines]} for page in doc.pages],
        "images": [_fields(image, Image) for image in doc.images.values()],
        "parser_blocks": doc.parser_blocks,
        "blocks": [_fields(block, Block) | {"rows": [row.cells for row in block.rows]} for block in doc.blocks],
        "manifest": doc.manifest,
    }
    (directory / "document.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def load(directory: str | Path) -> Document:
    payload = json.loads((Path(directory) / "document.json").read_text(encoding="utf-8"))
    pages: list[Page] = []
    for entry in payload["pages"]:
        lines = [Line(**line) for line in entry.pop("lines")]
        page = Page(**entry)
        page.lines = lines
        pages.append(page)
    blocks: list[Block] = []
    for entry in payload["blocks"]:
        rows = [Row(cells=row) for row in entry.pop("rows", [])]
        block = Block(**entry)
        block.rows = rows
        blocks.append(block)
    doc = Document(
        source=payload["source"],
        facts=Facts(**payload["facts"]),
        pages=pages,
        images={image["id"]: Image(**image) for image in payload["images"]},
        manifest=payload["manifest"],
    )
    doc.parser_blocks = {int(key): value for key, value in payload["parser_blocks"].items()}
    doc.blocks = blocks
    return doc


def _fields(record, cls) -> dict:
    return {name: getattr(record, name) for name in cls.__slots__}
