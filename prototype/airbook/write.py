"""Stage 7: write the book.

`book.json` is the product. `book.md` is a debug view for reading a section or
two during development, not a second output format.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .model import Document

CACHE_DIR = ".airbook-cache"


def cache_dir(source: str | Path) -> Path:
    path = Path(source)
    digest = hashlib.sha256(str(path.resolve()).encode("utf-8")).hexdigest()[:16]
    return path.parent / CACHE_DIR / digest


def run(doc: Document, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    target = out / "book.json"
    target.write_text(json.dumps(_json(doc), ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "book.md").write_text(_markdown(doc), encoding="utf-8")
    return target


def _json(doc: Document) -> dict:
    section_of = {block_id: section.id for section in doc.sections for block_id in section.blocks}
    return {
        "schema": 2,
        "source": Path(doc.source).name,
        "title": doc.identity.title,
        "author": doc.identity.author,
        "aliases": doc.identity.aliases,
        "identity_sources": doc.identity.sources,
        "manifest": doc.manifest,
        "pages": [
            {
                "number": page.number,
                "label": page.label,
                "kind": page.kind,
                "source": page.source,
                "width": round(page.width, 1),
                "height": round(page.height, 1),
                "chrome": [line.text for line in page.lines if line.role != "content"],
            }
            for page in doc.pages
        ],
        "blocks": [
            {
                "id": block.id,
                "page": block.page,
                "pages": block.pages,
                "section": section_of.get(block.id),
                "kind": block.kind,
                "level": block.level,
                "text": block.text,
                "bbox": [round(value, 1) for value in (block.x, block.y, block.w, block.h)],
                "rows": [row.cells for row in block.rows] or None,
                "asset": block.asset,
            }
            for block in doc.blocks
        ],
        "sections": [
            {
                "id": section.id,
                "title": section.title,
                "level": section.level,
                "role": section.role,
                "read_default": section.read_default,
                "first_page": section.first_page,
                "last_page": section.last_page,
                "blocks": section.blocks,
            }
            for section in doc.sections
        ],
        "toc": doc.toc,
        "assets": [
            {
                "id": asset.id,
                "kind": asset.kind,
                "page": asset.page,
                "bbox": [round(value, 1) for value in (asset.x, asset.y, asset.w, asset.h)],
                "path": Path(asset.path).name,
            }
            for asset in doc.assets
        ],
    }


def _markdown(doc: Document) -> str:
    lines = [f"# {doc.identity.title or Path(doc.source).stem}", ""]
    if doc.identity.author:
        lines += [f"*{doc.identity.author}*", ""]
    by_id = {block.id: block for block in doc.blocks}
    for section in doc.sections:
        if not section.read_default:
            continue
        lines += [f"## {section.title}", ""]
        for block_id in section.blocks:
            block = by_id.get(block_id)
            if block:
                lines += [_block_md(block), ""]
    return "\n".join(lines)


def _block_md(block) -> str:
    if block.kind == "heading":
        return f"### {block.text}"
    if block.kind == "quote":
        return f"> {block.text}"
    if block.kind == "code":
        return f"```\n{block.text}\n```"
    if block.kind == "table" and block.rows:
        return "\n".join(" | ".join(row.cells) for row in block.rows)
    return block.text
