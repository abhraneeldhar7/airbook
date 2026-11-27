"""Text cleanup: byte codes to characters. No styling, no markup."""

import re
import unicodedata

LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\ufb05": "st",
    "\ufb06": "st",
}

WHITESPACE = {"\u00a0": " ", "\u2007": " ", "\u202f": " ", "\u2009": " ",
              "\u200a": " ", "\u2002": " ", "\u2003": " ", "\u200b": ""}

MOJIBAKE = re.compile(r"[\u00c2-\u00c3][\u0080-\u00bf]")

WORD_JOINERS = re.compile(r"[\u00ad\u200b\u200c\u200d\ufeff]")


def fix_mojibake(text):
    """Repair UTF-8 bytes that were decoded as Latin-1."""
    def repair(match):
        raw = match.group(0).encode("latin-1")
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return match.group(0)

    return MOJIBAKE.sub(repair, text)


def clean(text):
    for source, target in LIGATURES.items():
        text = text.replace(source, target)
    for source, target in WHITESPACE.items():
        text = text.replace(source, target)
    text = WORD_JOINERS.sub("", text)
    if MOJIBAKE.search(text):
        text = fix_mojibake(text)
    text = unicodedata.normalize("NFC", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def is_blank(text):
    return not clean(text).strip()
