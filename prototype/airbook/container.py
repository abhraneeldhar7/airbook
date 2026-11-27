"""Stage 6 emit: write the .airbook container."""

import hashlib
import json
import os
import zipfile

from . import SCHEMA_VERSION


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write(path, manifest, sections, assets):
    """Container: manifest.json, sections/NNNN.json, assets/<id>.png."""
    temporary = path + ".tmp"
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        archive.writestr("manifest.json", _json(manifest))
        for number, section in enumerate(sections, start=1):
            archive.writestr(f"sections/{number:04d}.json", _json(section.to_dict()))
        for asset in assets:
            archive.writestr(f"assets/{asset['id']}.png", asset["bytes"])
    os.replace(temporary, path)


def manifest(source, document, metrics, sections, labels):
    return {
        "schema": SCHEMA_VERSION,
        "source": {"file": os.path.basename(source), "sha256": sha256(source),
                   "pages": document.page_count, "format": "pdf"},
        "meta": {"title": document.meta.get("title", ""),
                 "author": document.meta.get("author", "")},
        "pagination": labels,
        "metrics": {key: round(value, 2) for key, value in metrics.items()},
        "toc": [{"title": section.title, "page": section.page, "section": number}
                for number, section in enumerate(sections, start=1)],
        "sections": [{"number": number, "title": section.title, "role": section.role,
                      "page": section.page, "blocks": len(section.blocks),
                      "label": section.label}
                     for number, section in enumerate(sections, start=1)],
    }


def read(path):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        manifest = json.loads(archive.read("manifest.json"))
        sections = [json.loads(archive.read(name)) for name in sorted(names)
                    if name.startswith("sections/")]
        assets = [name for name in names if name.startswith("assets/")]
    return manifest, sections, assets


def _json(value):
    return json.dumps(value, ensure_ascii=False, indent=1)
