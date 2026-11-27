"""Stage 2: measure the book.

A handful of numbers describing what is normal for this file. Stages 3 and 4 use
them instead of absolute thresholds, which is what keeps the parser honest across
wildly different layouts. Nothing here is stored in the output.
"""

from collections import Counter


def measure(document):
    body_size = _body_size(document)
    leading = _leading(document, body_size)
    return {
        "page_width": _median_page_width(document),
        "body_size": body_size,
        "leading": leading,
        "indent": _indent(document, body_size),
        "columns": _columns(document, body_size),
        "folio_gap": _folio_gap(document, body_size, leading),
    }


def _body_size(document):
    """Character-weighted mode of span sizes: the size most text is set in."""
    weights = Counter()
    for line in document.lines():
        for span in line.spans:
            weights[round(span.size, 1)] += len(span.text)
    if not weights:
        return 10.0
    return max(weights, key=lambda size: (weights[size], size))


def _leading(document, body_size):
    """Most common baseline step among body sized lines."""
    gaps = Counter()
    for page in document.pages:
        lines = sorted(page.lines, key=lambda line: line.y0)
        for previous, current in zip(lines, lines[1:]):
            if abs(previous.size - body_size) > 0.3 or abs(current.size - body_size) > 0.3:
                continue
            step = round(current.y0 - previous.y0, 1)
            if 0 < step <= body_size * 3:
                gaps[step] += 1
    if not gaps:
        return round(body_size * 1.2, 1)
    return gaps.most_common(1)[0][0]


def _indent(document, body_size):
    """Typical first line offset from the common left edge of body lines."""
    lefts = Counter(round(line.x0, 1) for line in document.lines()
                    if abs(line.size - body_size) < 0.3)
    if not lefts:
        return 0.0
    left = lefts.most_common(1)[0][0]
    offsets = Counter(round(line.x0 - left, 1) for line in document.lines()
                      if abs(line.size - body_size) < 0.3)
    offsets.pop(0, None)
    candidates = [(offset, count) for offset, count in offsets.items()
                  if 0 < offset <= body_size * 3]
    if not candidates:
        return 0.0
    return max(candidates, key=lambda item: item[1])[0]


def _columns(document, body_size):
    """Two columns only when a real vertical gutter is seen across most pages.

    Body lines crossing the page centre mean one column, however narrow it is set.
    """
    split = 0
    pages = 0
    for page in document.pages:
        body = [line for line in page.lines if abs(line.size - body_size) < 0.3]
        if len(body) < 10:
            continue
        pages += 1
        if any(line.x0 < page.width / 2 < line.x1 for line in body):
            continue
        left = [line for line in body if line.x1 <= page.width / 2]
        right = [line for line in body if line.x0 >= page.width / 2]
        if not left or not right:
            continue
        if min(line.x0 for line in right) - max(line.x1 for line in left) > body_size * 1.5:
            split += 1
    return 2 if pages and split >= pages * 0.6 else 1


def _folio_gap(document, body_size, leading):
    """Distance from the nearest body line at which furniture may sit.

    A margin line is two leadings away from real text. A normal line is one.
    """
    steps = []
    for page in document.pages:
        lines = sorted(page.lines, key=lambda line: line.y0)
        if len(lines) < 3:
            continue
        steps.append(lines[1].y0 - lines[0].y0)
        steps.append(lines[-1].y0 - lines[-2].y0)
    steps = [step for step in steps if step > 0]
    if not steps:
        return leading * 2
    return max(leading, sorted(steps)[len(steps) // 4]) + body_size * 0.5


def _median_page_width(document):
    widths = sorted(page.width for page in document.pages)
    return widths[len(widths) // 2] if widths else 612.0
