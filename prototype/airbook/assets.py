"""Stage 6 assets: crop figures from the source PDF."""

import io

import pymupdf

MAX_DPI = 300
MIN_SIZE = 20


def collect(document_path, pages):
    """Crop every figure. Returns assets and the PageImage records with ids set."""
    doc = pymupdf.open(document_path)
    assets = []
    try:
        for page in pages:
            kept = []
            for number, image in enumerate(page.images, start=1):
                rect = pymupdf.Rect(image.bbox)
                if rect.width < MIN_SIZE or rect.height < MIN_SIZE:
                    continue
                image.asset = f"p{page.index:04d}t{number}"
                pixmap = doc[page.index].get_pixmap(clip=rect, dpi=_dpi(rect))
                assets.append({"id": image.asset, "bytes": bytes(pixmap.tobytes("png"))})
                kept.append(image)
            page.images = kept
    finally:
        doc.close()
    return assets


def _dpi(rect):
    """Keep full resolution when the place is small, up to the cap."""
    needed = rect.width * 2.5
    return int(min(MAX_DPI, max(150, needed)))
