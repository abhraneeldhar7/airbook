"""Text cleanup applied when lines and pages are joined.

Conservative on purpose. Nothing here rewrites wording, and nothing runs inside
code blocks. A hyphen that ends a line is the only case where characters change,
because dehyphenation has exactly two possible outcomes and one of them is known.
"""

from __future__ import annotations

from .measure import join_words, normalize

MIN_STEM = 4
# Prefixes that keep their hyphen when a word is split over a line break
KEEP_HYPHEN = frozenset(
    (
        "self", "well", "non", "re", "co", "pre", "anti", "multi", "cross", "half",
        "long", "short", "up", "down", "in", "out", "over", "under", "post", "semi",
    )
)
TERMINAL = (".", "?", "!", ":", ";", '"', "”", "’", ")")


def join_lines(lines: list[str]) -> str:
    """Join the lines of a paragraph, repairing a word split at a line end.

    A hyphen inside a line is source text and is never touched, even when it
    stands in for a dash or joins a compound.
    """
    if not lines:
        return ""
    text = normalize(lines[0])
    for raw in lines[1:]:
        line = normalize(raw)
        if not line:
            continue
        if _breakable(text, line):
            head = text[:-1]
            if head.rsplit(" ", 1)[-1].lower() in KEEP_HYPHEN:
                text = f"{head}-{line}"
            else:
                text = head + line
            continue
        text = join_words(text, line)
    return text


def _breakable(text: str, line: str) -> bool:
    """A line end hyphen is a word break only when the piece before it is word sized.

    Short pieces are almost always a compound first part ("self-", "co-"), which
    keeps its hyphen rather than guessing at the rest of the word.
    """
    if not (text.endswith("-") and len(text) > 1 and text[-2].isalpha() and line[:1].islower()):
        return False
    piece = text[:-1].rsplit(" ", 1)[-1]
    return len(piece) >= MIN_STEM


def continues(previous: str, following: str) -> bool:
    """True when the following block carries on the sentence of the previous one."""
    if not previous or not following or len(previous) < 40:
        return False
    if previous.endswith(TERMINAL):
        return False
    first = following.split(" ", 1)[0]
    return bool(first) and (first[:1].islower() or previous.endswith("-"))


def stitch(previous: str, following: str) -> str:
    """Join two blocks across a page break, dehyphenating when the page broke a word."""
    return join_lines([previous, following])
