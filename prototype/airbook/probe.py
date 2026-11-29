"""Stage 0: read the PDF container.

Metadata, outline and page labels are cheap and exact, so they are read before
any page is rendered. pypdf is used because liteparse exposes PDF structure
metadata but not /Info or the outline.
"""

from __future__ import annotations

import re
from pathlib import Path

from pypdf import PdfReader

from .measure import alnum, normalize
from .model import Facts, Identity

XMP_TITLE = re.compile(r"<dc:title>.*?<rdf:li[^>]*>(.*?)</rdf:li>", re.S)
XMP_CREATOR = re.compile(r"<dc:creator>.*?<rdf:li[^>]*>(.*?)</rdf:li>", re.S)
GENERIC_TITLES = {"untitled", "document", "title", "book", "pdf", "microsoft word", "word", "unknown"}
FILENAME_NOISE = re.compile(
    r"(www\.[\w.-]+|[\w-]+\.(pdf|epub|mobi|djvu|azw3)|\((19|20)\d{2}\)|\b(19|20)\d{2}\b"
    r"|\bedition\b|\bebook\b|\blibgen\w*\b|\bannas?-archive\b|\bbibis\b)",
    re.I,
)


def probe(path: str | Path) -> Facts:
    reader = PdfReader(str(path), strict=False)
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception:
            return Facts(pages=len(reader.pages), encrypted=True)

    info = {}
    for key, value in (reader.metadata or {}).items():
        name = str(key).lstrip("/")
        text = normalize(str(value))
        if text:
            info[name] = text

    facts = Facts(pages=len(reader.pages), info=info)
    try:
        facts.outline = _outline(reader)
    except Exception:
        facts.outline = []
    try:
        facts.page_labels = [str(label) if label is not None else None for label in reader.page_labels]
    except Exception:
        facts.page_labels = []
    sizes: dict[str, int] = {}
    for page in reader.pages:
        box = page.mediabox
        key = f"{round(float(box.width))}x{round(float(box.height))}"
        sizes[key] = sizes.get(key, 0) + 1
    facts.page_sizes = sizes
    return facts


def _outline(reader: PdfReader) -> list[dict]:
    entries: list[dict] = []
    _walk(reader, reader.outline, 0, entries)
    return entries


def _walk(reader: PdfReader, tree: list, depth: int, out: list[dict]) -> None:
    for item in tree:
        if isinstance(item, list):
            _walk(reader, item, depth + 1, out)
        elif getattr(item, "title", None):
            try:
                page = reader.get_destination_page_number(item) + 1
            except Exception:
                page = 0
            title = normalize(item.title)
            if title:
                out.append({"level": depth, "title": title, "page": page})


def identity_candidates(facts: Facts, source: str) -> Identity:
    """Title and author from the container, most reliable source first."""
    xmp_title, xmp_author = _xmp_names(facts.xmp)
    title, sources = _pick(
        [(facts.info.get("Title", ""), "info"), (xmp_title, "xmp"), (_filename_title(source), "filename")]
    )
    author, _ = _pick([(facts.info.get("Author", ""), "info"), (xmp_author, "xmp")])
    return Identity(title=title, author=author, aliases=aliases(title), sources=sources)


def title_on_page(doc, page) -> str:
    """Title text as the page prints it, when a title page lays it out in parts.

    A cover often stacks the title over a subtitle over the author. Corpus titles
    are exact but may be truncated by whatever wrote them, so a page that
    contains the metadata title is read again for its printed form.
    """
    text = " ".join(line.text for line in page.lines).strip()
    if not text:
        return ""
    known = [alnum(word) for word in doc.identity.title.split() if len(alnum(word)) >= 3]
    if not known:
        return ""
    joined = alnum(text)
    if not all(word in joined for word in known):
        return ""
    return text


def _xmp_names(xmp: str) -> tuple[str, str]:
    title = XMP_TITLE.search(xmp or "")
    author = XMP_CREATOR.search(xmp or "")
    return (
        normalize(clean_identity_text(title.group(1))) if title else "",
        normalize(clean_identity_text(author.group(1))) if author else "",
    )


def _pick(candidates: list[tuple[str, str]]) -> tuple[str, list[str]]:
    for value, source in candidates:
        cleaned = clean_identity_text(value)
        if cleaned and cleaned.lower() not in GENERIC_TITLES:
            return cleaned, [source]
    return "", []


def clean_identity_text(value: str) -> str:
    text = normalize(value or "")
    text = FILENAME_NOISE.sub(" ", text)
    text = re.sub(r"[_]+", " ", text)
    text = re.sub(r"^\s*by\s+", "", text, flags=re.I)
    return re.sub(r"\s{2,}", " ", text).strip(" -,:;")


def _filename_title(source: str) -> str:
    return clean_identity_text(Path(source).stem.replace("_", " "))


def aliases(title: str) -> list[str]:
    """Normalised spellings a page may use when repeating the title."""
    if not title:
        return []
    forms = {title, title.split(":")[0].strip(), re.sub(r"\s*\(.*?\)", "", title).strip()}
    return sorted({alnum(f) for f in forms if len(alnum(f)) >= 3})
