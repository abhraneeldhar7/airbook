"""Step 2: page furniture.

Repeated lines outside the body band are headers, footers and page numbers. This stage finds them
by counting, never by matching known words. It needs every page, so it runs on the whole book.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from statistics import median

from .book import Book, Line

ROMAN = re.compile(r"^[ivxlcdm]+$", re.IGNORECASE)
DIGITS = re.compile(r"^\d+$")
NOISE = ".,;:!?()[]{}\"'*-_|/\\"


def run(book: Book) -> dict:
    body, margin, spacing, band = _typography(book)
    book.meta["typography"] = {
        "body_size": body,
        "margin": margin,
        "spacing": spacing,
        "band": band,
    }
    pages = book.pages
    marks: dict[str, str] = {}

    candidates = _candidates(book, band)
    for parity in (0, 1):
        subset = [item for item in candidates if item["page"] % 2 == parity]
        if not subset:
            continue
        pages_in_parity = [p.index for p in pages if p.index % 2 == parity]
        position = {page: index for index, page in enumerate(pages_in_parity)}
        for group in _group(subset):
            for item in _mark_runs(group, position):
                marks[item["line"].id] = _role(item)

    numbers = _page_numbers(candidates, book)
    for page_index, (label, value, line_id) in numbers.items():
        marks[line_id] = "number"

    for page in pages:
        for line in page.lines:
            line.role = marks.get(line.id, "content")
        label, value, _ = numbers.get(page.index, (None, None, None))
        page.label, page.label_value = label, value
        content = [line for line in page.lines if line.role == "content"]
        page.empty = not content
        words = sum(len(line.text.split()) for line in content)
        page.kind = "divider" if 0 < words <= 12 else "content"
        if page.empty:
            page.kind = "empty"

    return {
        "body_size": body,
        "body_margin": margin,
        "spacing": spacing,
        "band": band,
        "furniture_lines": len(marks),
        "long_furniture": sum(
            1 for page in pages for line in page.lines if line.role == "footer" and len(line.text) > 120
        ),
        "labelled_pages": sum(1 for page in pages if page.label),
        "empty_pages": sum(1 for page in pages if page.empty),
        "divider_pages": sum(1 for page in pages if page.kind == "divider"),
    }


def _typography(book: Book) -> tuple[float, float, float, tuple[float, float]]:
    sizes: Counter[float] = Counter()
    for page in book.pages:
        for line in page.lines:
            if len(line.text) >= 20:
                sizes[line.size] += len(line.text)
    body = sizes.most_common(1)[0][0] if sizes else 10.0

    margin: Counter[float] = Counter()
    for page in book.pages:
        for line in page.lines:
            if len(line.text) >= 20 and abs(line.size - body) <= 0.12 * body:
                margin[line.x] += 1
    left = margin.most_common(1)[0][0] if margin else 0.0

    gaps: Counter[float] = Counter()
    for page in book.pages:
        body_lines = _body_lines(page.lines, body)
        for above, below in zip(body_lines, body_lines[1:]):
            gap = round(below.y - above.y)
            if gap > 0:
                gaps[gap] += 1
    spacing = float(gaps.most_common(1)[0][0]) if gaps else 0.0

    tops = []
    bottoms = []
    for page in book.pages:
        body_lines = _body_lines(page.lines, body)
        if body_lines:
            tops.append(min(line.y for line in body_lines))
            bottoms.append(max(line.bottom for line in body_lines))
    band = (_percentile(tops, 5), _percentile(bottoms, 95)) if tops else (0.0, 0.0)
    return body, left, spacing, band


def _body_lines(lines: list[Line], body: float) -> list[Line]:
    return [line for line in lines if abs(line.size - body) <= 0.12 * body and len(line.text) >= 20]


def _percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    k = (len(ordered) - 1) * pct / 100.0
    lower = int(k)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (k - lower)


def _candidates(book: Book, band: tuple[float, float]) -> list[dict]:
    top, bottom = band
    found = []
    for page in book.pages:
        for line in page.lines:
            if not line.text.strip():
                continue
            outside = line.bottom < top - 2 or line.y > bottom + 2
            edge = line.y < 8 or line.bottom > page.height - 8
            if not (outside or edge):
                continue
            value, style = _value(line.text)
            if value is not None:
                tokens = [(value, line.text.strip())]
                norm = "#"
            else:
                tokens = [(int(m.group()), m.group()) for m in re.finditer(r"\d+", line.text)]
                norm = _normalise(line.text)
            found.append(
                {
                    "page": page.index,
                    "line": line,
                    "zone": "top" if line.y < page.height / 2 else "bottom",
                    "bucket": int(line.x // 20) * 20,
                    "norm": norm,
                    "tokens": tokens,
                }
            )
    return found


def _group(items: list[dict]) -> list[list[dict]]:
    groups: dict[tuple[str, int, str], list[dict]] = defaultdict(list)
    for item in items:
        groups[(item["zone"], item["bucket"], item["norm"])].append(item)
    return [group for group in groups.values() if len(group) >= 3]


def _mark_runs(items: list[dict], position: dict[int, int]) -> list[dict]:
    items = sorted(items, key=lambda item: position[item["page"]])
    runs: list[list[dict]] = [[items[0]]]
    for item in items[1:]:
        if position[item["page"]] - position[runs[-1][-1]["page"]] <= 2:
            runs[-1].append(item)
        else:
            runs.append([item])

    marked: list[dict] = []
    for group in runs:
        span = position[group[-1]["page"]] - position[group[0]["page"]] + 1
        if span >= 10 and len(group) / span >= 0.65:
            marked.extend(group)
    return marked


def _page_numbers(candidates: list[dict], book: Book) -> dict[int, tuple[str, int, str]]:
    """Find a number token that advances with the page, even when it is embedded in a footer.

    A footer like "12 | Chapter 3: Title" carries the page number in its first token. Any token
    position can be the page number, so each one is tested for a run where value advances by one
    per page. Standalone numbers are tested last so they win when both exist.
    """
    labels: dict[int, tuple[str, int, str]] = {}
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for item in candidates:
        if item["tokens"]:
            groups[(item["zone"], item["norm"])].append(item)

    runs: list[tuple[tuple[int, int], list[tuple[int, int, str, str]]]] = []
    for (_, norm), items in groups.items():
        items.sort(key=lambda item: item["page"])
        width = max(len(item["tokens"]) for item in items)
        for index in range(width):
            sequence = [
                (item["page"], item["tokens"][index][0], item["tokens"][index][1], item["line"].id)
                for item in items
                if len(item["tokens"]) > index
            ]
            for run in _progress_runs(sequence):
                runs.append(((_is_number_only(norm), -len(run)), run))

    runs.sort(key=lambda pair: pair[0])
    for _, run in runs:
        for page, value, raw, line_id in run:
            if page not in labels:
                labels[page] = (raw, value, line_id)
    return labels


def _is_number_only(norm: str) -> int:
    return 0 if norm == "#" else 1


def _progress_runs(sequence: list[tuple[int, int, str, str]]) -> list[list[tuple[int, int, str, str]]]:
    if not sequence:
        return []
    runs: list[list[tuple[int, int, str, str]]] = [[sequence[0]]]
    for item in sequence[1:]:
        previous = runs[-1][-1]
        step = item[0] - previous[0]
        if step <= 3 and item[1] - previous[1] == step:
            runs[-1].append(item)
        else:
            runs.append([item])
    return [group for group in runs if len(group) >= 3]


def _normalise(text: str) -> str:
    value = re.sub(r"\d+", "#", text.lower())
    value = re.sub(r"\s+", " ", value).strip(NOISE + " ")
    return value


def _value(text: str) -> tuple[int | None, str | None]:
    clean = text.strip(NOISE + " ")
    if DIGITS.match(clean):
        return int(clean), "arabic"
    if ROMAN.match(clean):
        return _roman(clean), "roman"
    return None, None


def _roman(text: str) -> int:
    values = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}
    total = 0
    previous = 0
    for character in reversed(text.lower()):
        value = values[character]
        total += value if value >= previous else -value
        previous = max(previous, value)
    return total


def _role(item: dict) -> str:
    if item["norm"] == "#":
        return "number"
    return "header" if item["zone"] == "top" else "footer"
