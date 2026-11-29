"""Stage 6: assets.

Covers, figures and page renders are written next to `book.json`, so the reader
links to files instead of carrying image bytes. Repeated images (a promo strip
or a page background) are not figures.
"""

from __future__ import annotations

from pathlib import Path

from liteparse import LiteParse

from .model import Asset, Document, Image

FIGURE_MIN_COVERAGE = 0.02
FIGURE_MAX_COVERAGE = 0.90
COVER_MIN_COVERAGE = 0.55
REPEAT_LIMIT = 2
RENDER_DPI = 150


def run(doc: Document, out: Path) -> None:
    directory = out / "assets"
    directory.mkdir(parents=True, exist_ok=True)
    doc.assets = []
    _cover(doc, directory)
    _figures(doc, directory)
    for block in doc.blocks:
        block.asset = _figure_for(doc, block)


def _figure_for(doc: Document, block) -> str | None:
    """Path of the figure asset that belongs to a block, by page and overlap."""
    for asset in doc.assets:
        if asset.kind != "figure" or asset.page != block.page:
            continue
        if asset.y + asset.h < block.y or block.y + block.h < asset.y:
            continue
        return asset.path
    return None


def _cover(doc: Document, directory: Path) -> None:
    page = next((entry for entry in doc.pages if entry.number == 1), None)
    if page is None:
        return
    image = _largest(doc, page)
    if image and image.file:
        target = directory / f"cover{Path(image.file).suffix or '.img'}"
        target.write_bytes(Path(image.file).read_bytes())
        doc.assets.append(Asset("cover", "cover", 1, image.x, image.y, image.w, image.h, str(target)))
        return
    rendered = _render(doc, [1], directory)
    if rendered:
        doc.assets.append(Asset("cover", "cover", 1, 0.0, 0.0, page.width, page.height, rendered[0]))


def _figures(doc: Document, directory: Path) -> None:
    repeats = _repeats(doc)
    wanted = sorted(
        {
            page.number
            for page in doc.pages
            for image in _images(doc, page)
            if _is_figure(page, image, repeats)
        }
    )
    if not wanted:
        return
    rendered = _render(doc, wanted, directory)
    shots = dict(zip(wanted, rendered))
    for page in doc.pages:
        for image in _images(doc, page):
            if not _is_figure(page, image, repeats) or page.number not in shots:
                continue
            doc.assets.append(
                Asset(f"p{page.number}i{image.id}", "figure", page.number, image.x, image.y, image.w, image.h, shots[page.number])
            )


def _images(doc: Document, page) -> list[Image]:
    return [doc.images[key] for key in page.image_ids if key in doc.images]


def _largest(doc: Document, page) -> Image | None:
    images = _images(doc, page)
    return max(images, key=lambda image: image.w * image.h) if images else None


def _is_figure(page, image: Image, repeats: dict[str, int]) -> bool:
    area = page.width * page.height
    coverage = (image.w * image.h) / area if area else 0.0
    if image.duplicate_of or repeats.get(image.sha, 0) > REPEAT_LIMIT:
        return False
    if page.number <= 2 and coverage >= COVER_MIN_COVERAGE:
        return False
    return FIGURE_MIN_COVERAGE <= coverage <= FIGURE_MAX_COVERAGE


def _repeats(doc: Document) -> dict[str, int]:
    counts: dict[str, int] = {}
    for image in doc.images.values():
        counts[image.sha] = counts.get(image.sha, 0) + 1
    return counts


def _render(doc: Document, pages: list[int], directory: Path) -> list[str]:
    parser = LiteParse(quiet=True, dpi=RENDER_DPI)
    paths: list[str] = []
    for shot in parser.screenshot(doc.source, page_numbers=pages):
        target = directory / f"page{shot.page_num}.png"
        target.write_bytes(shot.image_bytes)
        paths.append(str(target))
    return paths
