"""Run every stage in order."""

from __future__ import annotations

from pathlib import Path

from . import assets, blocks, flow, ingest, margins, outline, pages, probe, write
from .model import Document


def load(path: str | Path, ocr: str = "auto") -> Document:
    """Parse a PDF, reusing the saved parse so tuning stages never re-OCRs."""
    path = Path(path)
    cache = write.cache_dir(path)
    if cache.exists():
        return ingest.load(cache)
    doc = ingest.parse_pdf(path, ocr=ocr)
    ingest.dump(doc, cache)
    return doc


def analyse(doc: Document) -> Document:
    """Every stage except writing, in order."""
    doc.identity = probe.identity_candidates(doc.facts, doc.source)
    ingest.attach_blocks(doc)
    pages.run(doc)
    margins.run(doc)
    margins.apply_labels(doc)
    blocks.run(doc)
    flow.run(doc)
    outline.run(doc)
    return doc


def build(path: str | Path, out: str | Path, ocr: str = "auto") -> Document:
    doc = analyse(load(path, ocr=ocr))
    directory = Path(out)
    assets.run(doc, directory)
    write.run(doc, directory)
    return doc
