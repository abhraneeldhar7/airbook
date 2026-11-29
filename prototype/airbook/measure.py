"""Text measurements shared by every stage.

Kept in one place so page decisions, blocks and cleanup never disagree about
what counts as usable text.
"""

from __future__ import annotations

import re

ROMAN = re.compile(r"^(?=[ivxlcdm]+$)[ivxlcdm]+$", re.IGNORECASE)
NUMBER = re.compile(r"^\d{1,4}$")
DIGITS = re.compile(r"\d")
ALPHA = re.compile(r"[A-Za-z]")
SPACES = re.compile(r"\s+")
LIGATURES = str.maketrans({"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"})
ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)
SOFT_HYPHEN = dict.fromkeys(map(ord, "\u00ad\u2011"), None)


def alpha_ratio(text: str) -> float:
    meaningful = [c for c in text if not c.isspace()]
    if not meaningful:
        return 0.0
    return len(ALPHA.findall(text)) / len(meaningful)


def digit_ratio(text: str) -> float:
    meaningful = [c for c in text if not c.isspace()]
    if not meaningful:
        return 0.0
    return len(DIGITS.findall(text)) / len(meaningful)


def is_number(text: str) -> bool:
    return bool(NUMBER.match(text.strip()))


def is_roman(text: str) -> bool:
    return bool(ROMAN.match(text.strip()))


def roman_value(text: str) -> int | None:
    """Value of a roman numeral, or None when it is not one."""
    text = text.strip().lower()
    if not ROMAN.match(text):
        return None
    values = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}
    total = 0
    previous = 0
    for char in reversed(text):
        value = values[char]
        total += value if value >= previous else -value
        previous = value
    return total


def label_value(label: str | None) -> int | None:
    """Printed value of a page label. A stray 0 tells us it cannot be trusted."""
    if not label:
        return None
    text = label.strip()
    if NUMBER.match(text):
        return int(text)
    return roman_value(text)


def words(text: str) -> list[str]:
    return text.split()


def join_words(left: str, right: str) -> str:
    """Join two pieces of text, restoring the space a tight kern swallowed.

    A word that ends where the next begins with no space is almost always two
    words whose gap fell under the spacing threshold: each side of the seam is
    word sized and the seam is not part of a long run of letters.
    """
    if not left or not right:
        return left + right
    if left[-1].isspace() or right[0].isspace():
        return left + right
    if not (left[-1].isalpha() and right[0].isalpha()):
        return left + right
    tail = left.rsplit(" ", 1)[-1]
    head = right.split(" ", 1)[0]
    if len(tail) >= MIN_SEAM and len(head) >= MIN_SEAM:
        return f"{left} {right}"
    return left + right


MIN_SEAM = 3


def normalize(text: str) -> str:
    """NFKC, ligatures, zero width marks and whitespace. Safe for every kind of text."""
    import unicodedata

    text = unicodedata.normalize("NFKC", text)
    text = text.translate(LIGATURES).translate(ZERO_WIDTH).translate(SOFT_HYPHEN)
    return SPACES.sub(" ", text).strip()


def alnum(text: str) -> str:
    """Lowercase letters and digits only, for comparing identity strings."""
    return "".join(c for c in text.lower() if c.isalnum())


def normalize_key(text: str) -> str:
    """Comparison key for repeated text: letters and digits, case dropped."""
    return alnum(normalize(text))
