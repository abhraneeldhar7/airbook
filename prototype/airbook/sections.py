"""Stage 5 sections: chapters and front, body, back matter."""

import re
from dataclasses import dataclass, field

FRONT = {"dedication", "epigraph", "contents", "table of contents", "list of illustrations",
         "list of figures", "introduction", "preface", "foreword", "acknowledgements",
         "acknowledgments"}
BACK = {"endnotes", "notes", "footnotes", "appendix", "appendices", "works cited",
        "bibliography", "glossary", "index", "further reading", "further readings",
        "textual notes", "note on the text", "about the author", "about the editor",
        "abbreviations", "colophon"}
# A front matter title this long is really part of the reading flow.
FRONT_MIN_WORDS = 500
# At the end of the book a section this short is apparatus, not prose.
TINY_WORDS = 150
# Never more than a title page's worth of words: a reprinted cover, a half title.
TITLE_BLOCK_WORDS = 40


@dataclass
class Section:
    title: str
    role: str
    page: int
    blocks: list = field(default_factory=list)
    label: str = ""

    @property
    def words(self):
        return sum(len(block.text.split()) for block in self.blocks
                   if block.type in ("p", "verse", "heading"))

    def to_dict(self):
        out = {"title": self.title, "role": self.role, "page": self.page,
               "blocks": [block.to_dict() for block in self.blocks]}
        if self.label:
            out["label"] = self.label
        return out


def split(document, pages, labels):
    """Split the node stream at section starts.

    A section starts where the first content of a page is a title: a chapter or
    part title, or a named division such as WORKS CITED. Everything before the
    first start is front matter.
    """
    nodes = [node for page in pages for node in page]
    starts = _starts(document, nodes)
    first = nodes.index(starts[0]) if starts else len(nodes)

    sections = []
    if first:
        sections.append(Section(document.meta.get("title") or "front matter", "front", 0,
                                blocks=nodes[:first]))
    for index, start in enumerate(starts):
        end = nodes.index(starts[index + 1]) if index + 1 < len(starts) else len(nodes)
        sections.append(Section(start.text, "body", start.page,
                                blocks=nodes[nodes.index(start):end],
                                label=labels.get(start.page, "")))
    return _place(sections)


def _starts(document, nodes):
    """One candidate per page: the first real block, when it is a title."""
    first_of_page = {}
    for node in nodes:
        if node.type in ("heading", "divider"):
            first_of_page.setdefault(node.page, node)
    outline_pages = {entry.page for entry in document.outline}
    starts = []
    for node in first_of_page.values():
        if node.page in outline_pages or _reads_like_a_title(node.text):
            starts.append(node)
    return starts


def _reads_like_a_title(text):
    if len(text) > 120:
        return False
    if text.isupper():
        return True
    words = text.split()
    return 1 <= len(words) <= 12 and not text.endswith((".", ",", ";"))


def _place(sections):
    """Decide what each section is, from its name and its share of the book.

    Named front matter is front until it is as long as a real chapter. After the
    body starts, a section under a couple of pages is apparatus: an appendix
    page, a license, a blank-ended divider.
    """
    kept = [section for section in sections if section.blocks]
    body_seen = False
    for index, section in enumerate(kept):
        name = _name(section.title)
        if name in BACK:
            section.role = "back"
        elif name in FRONT and section.words < FRONT_MIN_WORDS:
            section.role = "front"
        elif body_seen and section.words < TINY_WORDS:
            section.role = "back"
        elif not body_seen and index <= 3 and section.words < TITLE_BLOCK_WORDS:
            section.role = "front"
        else:
            section.role = "body"
            body_seen = True
    return kept


def _name(title):
    return re.sub(r"[^a-z ]", " ", title.lower()).replace("  ", " ").strip()
