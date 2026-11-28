"""Step 7: write the container and a markdown view.

The JSON is the product. The markdown is a debug view for reading a few pages during development.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

from PIL import Image

from .book import Block, Book, Page

SCHEMA = 1


def run(book: Book, out_dir: str) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    name = Path(book.meta.get("source", "book")).stem

    book.assets = _assets(book, out)

    payload = _payload(book)
    json_path = out / f"{name}.json"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    md_path = out / f"{name}.md"
    md_path.write_text(_markdown(book), encoding="utf-8")

    return {
        "json": str(json_path),
        "markdown": str(md_path),
        "assets": len(book.assets),
        "bytes": json_path.stat().st_size,
    }


def _assets(book: Book, out: Path) -> list:
    """Crop every figure block out of a rendered page, once per page."""
    source = book.meta.get("source")
    figures = [
        (page, block)
        for page in book.pages
        for block in page.blocks
        if block.kind == "figure" and block.role == "content"
    ]
    if not source or not figures:
        return []

    from liteparse import LiteParse

    parser = LiteParse(ocr_enabled=False, quiet=True, dpi=200)
    numbers = sorted({page.source_page for page, _ in figures})
    shots = parser.screenshot(source, page_numbers=numbers)
    rendered = {shot.page_num: Image.open(io.BytesIO(shot.image_bytes)) for shot in shots}

    folder = out / "assets" / Path(source).stem
    folder.mkdir(parents=True, exist_ok=True)
    counters: dict[int, int] = {}
    assets = []

    for page, block in figures:
        image = rendered.get(page.source_page)
        if image is None:
            continue
        index = counters.get(page.index, 0)
        counters[page.index] = index + 1
        asset_id = f"a{page.index:04d}_{index:02d}"

        x1, y1, x2, y2 = block.bbox
        scale_x = image.width / page.width
        scale_y = image.height / page.height
        pad = 4
        left = max(0, int((x1 - pad) * scale_x))
        top = max(0, int((y1 - pad) * scale_y))
        right = min(image.width, int((x2 + pad) * scale_x))
        bottom = min(image.height, int((y2 + pad) * scale_y))
        if right - left < 8 or bottom - top < 8:
            continue

        relative = f"assets/{Path(source).stem}/{asset_id}.png"
        image.crop((left, top, right, bottom)).save(out / relative)
        block.asset = relative
        assets.append(
            {
                "id": asset_id,
                "page": page.index,
                "bbox": list(block.bbox),
                "file": relative,
                "caption": _caption(page, block),
            }
        )
    return assets


def _caption(page: Page, block: Block) -> str | None:
    try:
        index = page.blocks.index(block)
    except ValueError:
        return None
    for following in page.blocks[index + 1 : index + 3]:
        if following.kind == "caption":
            return following.text
        if following.kind not in ("paragraph", "heading"):
            break
    return None


def _payload(book: Book) -> dict:
    blocks = {}
    for page in book.pages:
        for block in page.blocks:
            blocks[block.id] = {
                "kind": block.kind,
                "role": block.role,
                "text": block.text,
                "pages": block.pages,
                "section": block.section,
                "level": block.level,
                "bbox": list(block.bbox),
                "asset": block.asset,
                "marks": block.marks,
            }

    return {
        "schema": SCHEMA,
        "meta": {
            "source": book.meta.get("source"),
            "pages": len(book.pages),
            "toc_check": book.meta.get("toc_check"),
            "typography": book.meta.get("typography"),
            "engine": "0.1.0",
        },
        "pages": [
            {
                "index": page.index,
                "source_page": page.source_page,
                "width": page.width,
                "height": page.height,
                "label": page.label,
                "label_value": page.label_value,
                "kind": page.kind,
                "empty": page.empty,
                "blocks": [block.id for block in page.blocks],
            }
            for page in book.pages
        ],
        "blocks": blocks,
        "sections": [
            {
                "id": section.id,
                "title": section.title,
                "level": section.level,
                "role": section.role,
                "read_default": section.read_default,
                "first_page": section.first_page,
                "last_page": section.last_page,
                "parent": section.parent,
                "blocks": section.blocks,
            }
            for section in book.sections
        ],
        "toc": book.toc,
        "assets": book.assets,
    }


def _markdown(book: Book) -> str:
    index: dict[str, Block] = {
        block.id: block for page in book.pages for block in page.blocks
    }
    lines: list[str] = []
    for section in book.sections:
        if not section.read_default:
            lines.append(f"<!-- skipped {section.role}: {section.title or '(untitled)'} -->")
            continue
        if section.title:
            lines.append(f"{'#' * min(section.level, 4)} {section.title}")
            lines.append("")
        for block_id in section.blocks:
            block = index.get(block_id)
            if block is None or block.role != "content" or block.kind == "heading":
                continue
            page = block.pages[0] if block.pages else ""
            lines.append(f"<!-- p{page} {block.kind} -->")
            if block.kind == "code":
                lines.extend(["```", block.text, "```", ""])
            elif block.kind == "quote":
                lines.extend([f"> {block.text}", ""])
            elif block.kind == "formula":
                lines.extend(["$$", block.text, "$$", ""])
            elif block.kind in ("figure", "table"):
                if block.kind == "figure" and block.asset:
                    lines.extend([f"![figure]({block.asset})", ""])
                else:
                    lines.extend([f"[{block.kind}]", ""])
            else:
                lines.extend([block.text, ""])
    return "\n".join(lines).rstrip() + "\n"
