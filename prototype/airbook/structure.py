"""Step 4: heading levels, sections and the contents check.

Levels come from style clusters, or from the numbering in the title when a book numbers its
headings. The printed contents page is detected, hidden, and used as a free correctness check.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from statistics import median

from .book import Block, Book, Section

NUMBERING = re.compile(r"^(\d+(?:\.\d+)*)\s+\S")
ENTRY = re.compile(r"^(.*?)\s+(\d{1,4}|[ivxlcdm]+)$", re.IGNORECASE)
NUMBER = re.compile(r"^[0-9]+$")
ROMAN = re.compile(r"^[ivxlcdm]+$", re.IGNORECASE)


def run(book: Book) -> dict:
    typography = book.meta.get("typography") or {}
    margin = typography.get("margin") or 0.0

    printed = _printed_contents(book)
    for page in book.pages:
        if page.kind == "toc":
            for block in page.blocks:
                if block.kind == "heading":
                    block.kind = "paragraph"

    levels = _levels(book, margin)
    sections = _sections(book, levels)
    check = _cross_check(book, sections, printed)

    book.sections = sections
    book.toc = [
        {"title": section.title or "", "level": section.level, "page": section.first_page, "section": section.id}
        for section in sections
        if section.title and section.level <= 3
    ]
    book.meta["toc_check"] = check

    return {
        "sections": len(sections),
        "levels": dict(Counter(section.level for section in sections)),
        "toc_entries": len(book.toc),
        "printed_contents_pages": sum(1 for page in book.pages if page.kind == "toc"),
        "printed_entries": len(printed),
        "toc_check": check,
    }


def _levels(book: Book, margin: float) -> dict[str, int]:
    headings = [block for page in book.pages for block in page.blocks if block.kind == "heading"]
    if not headings:
        return {}

    signatures: dict[tuple, list[Block]] = defaultdict(list)
    for block in headings:
        signature = (round(block.size, 1),)
        signatures[signature].append(block)

    ordered = sorted(signatures, key=lambda signature: signature[0], reverse=True)
    style_level = {signature: min(index + 1, 4) for index, signature in enumerate(ordered)}

    levels: dict[str, int] = {}
    for signature, blocks in signatures.items():
        for block in blocks:
            level = style_level[signature]
            numbered = NUMBERING.match(block.text)
            if numbered:
                level = min(4, numbered.group(1).count(".") + 1)
            levels[block.id] = level
    return levels


def _sections(book: Book, levels: dict[str, int]) -> list[Section]:
    sections: list[Section] = []
    stack: list[Section] = []
    current: Section | None = None

    for page in book.pages:
        if page.kind == "toc":
            section = Section(
                id=f"s{len(sections):03d}",
                title="Contents",
                level=1,
                first_page=page.index,
                last_page=page.index,
            )
            sections.append(section)
            stack.append(section)
            current = section
            for block in page.blocks:
                section.blocks.append(block.id)
                block.section = section.id
            continue

        for block in page.blocks:
            if block.role == "furniture":
                continue
            level = levels.get(block.id)
            if level is not None:
                while stack and stack[-1].level >= level:
                    stack.pop()
                parent = stack[-1].id if stack else None
                section = Section(
                    id=f"s{len(sections):03d}",
                    title=block.text.strip() or None,
                    level=level,
                    first_page=page.index,
                    last_page=page.index,
                    parent=parent,
                )
                sections.append(section)
                stack.append(section)
                current = section
                block.section = section.id
                block.level = level
                section.blocks.append(block.id)
                continue

            if current is None:
                current = Section(
                    id="s000",
                    title=None,
                    level=1,
                    first_page=page.index,
                    last_page=page.index,
                )
                sections.insert(0, current)
                stack.append(current)
            current.blocks.append(block.id)
            current.last_page = page.index
            block.section = current.id
    return sections


def _printed_contents(book: Book) -> list[dict]:
    entries: list[dict] = []
    for page in book.pages:
        if page.empty:
            continue
        content = [line for line in page.lines if line.role == "content"]
        page_entries: list[dict] = []

        for line in content:
            match = ENTRY.match(line.text.strip())
            if not match:
                continue
            title = match.group(1).strip(" .")
            if 2 <= len(title) and len(title.split()) <= 14:
                page_entries.append({"title": title, "printed": match.group(2)})

        rows: dict[int, list] = defaultdict(list)
        for line in content:
            rows[round(line.y / 3.0)].append(line)
        for row in rows.values():
            row.sort(key=lambda line: line.x)
            if len(row) < 2:
                continue
            last = row[-1].text.strip()
            if not (NUMBER.match(last) or ROMAN.match(last)):
                continue
            title = " ".join(part.text.strip() for part in row[:-1]).strip()
            if 2 <= len(title) and len(title.split()) <= 14:
                page_entries.append({"title": title, "printed": last})

        unique = {(entry["title"], entry["printed"]) for entry in page_entries}
        front = page.index < min(40, max(6, int(len(book.pages) * 0.1)))
        if front and len(unique) >= 4 and len(unique) >= 0.5 * max(1, len(content)):
            page.kind = "toc"
            entries.extend({"title": title, "printed": printed} for title, printed in unique)
    return entries


def _cross_check(book: Book, sections: list[Section], printed: list[dict]) -> str:
    if not printed:
        return "none"

    by_title = {}
    for section in sections:
        if section.title:
            by_title[_key(section.title)] = section

    offsets: Counter[int] = Counter()
    matches = 0
    for entry in printed:
        section = by_title.get(_key(entry["title"]))
        if section is None:
            continue
        page = book.pages[section.first_page]
        if page.label_value is None:
            continue
        value = _number(entry["printed"])
        if value is None:
            continue
        offsets[value - page.label_value] += 1
        matches += 1

    if matches < 3:
        return "insufficient"
    offset, count = offsets.most_common(1)[0]
    return f"pass offset={offset} matched={matches}" if count / matches >= 0.8 else f"mismatch matched={matches}"


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", text.lower()).strip()


def _number(text: str) -> int | None:
    text = text.strip()
    if NUMBER.match(text):
        return int(text)
    if ROMAN.match(text):
        values = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}
        total = 0
        previous = 0
        for character in reversed(text.lower()):
            value = values[character]
            total += value if value >= previous else -value
            previous = max(previous, value)
        return total
    return None
