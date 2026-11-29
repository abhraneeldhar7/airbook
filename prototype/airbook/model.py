"""Plain records passed between stages.

Every stage reads and writes only these records, so any stage can be re-run
against a cached document and the whole graph is JSON-serialisable.
Coordinates are points with a top-left origin. Pages are 1-based.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class Line:
    page: int
    text: str
    x: float
    y: float
    w: float
    h: float
    size: float
    bold: bool = False
    italic: bool = False
    mono: bool = False
    math: bool = False
    is_ocr: bool = False
    ocr_confidence: float | None = None
    role: str = "content"

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h


@dataclass(slots=True)
class Image:
    id: str
    page: int
    x: float
    y: float
    w: float
    h: float
    width: int
    height: int
    format: str | None
    sha: str
    file: str | None = None
    duplicate_of: str | None = None


@dataclass(slots=True)
class Row:
    cells: list[str]


@dataclass(slots=True)
class Block:
    id: str
    page: int
    kind: str
    text: str
    x: float
    y: float
    w: float
    h: float
    lines: list[int] = field(default_factory=list)
    level: int | None = None
    role: str = "content"
    pages: list[int] = field(default_factory=list)
    asset: str | None = None
    rows: list[Row] = field(default_factory=list)


@dataclass(slots=True)
class Page:
    number: int
    width: float
    height: float
    rotation: int = 0
    label: str | None = None
    label_value: int | None = None
    kind: str = "content"
    source: str = "native"
    text_coverage: float = 0.0
    image_coverage: float = 0.0
    largest_image_coverage: float = 0.0
    full_page_image: bool = False
    is_garbled: bool = False
    needs_ocr: bool = False
    reasons: list[str] = field(default_factory=list)
    column_count: int = 1
    figure_coverage: float = 0.0
    content_bounds: tuple[float, float, float, float] | None = None
    # Text read from the rendered page. Kept even when the native layer wins,
    # because two independent readers that agree are strong evidence.
    ocr_text: str = ""
    lines: list[Line] = field(default_factory=list)
    image_ids: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Asset:
    id: str
    kind: str
    page: int
    x: float
    y: float
    w: float
    h: float
    path: str
    width: int = 0
    height: int = 0


@dataclass(slots=True)
class Section:
    id: str
    title: str
    level: int
    blocks: list[str] = field(default_factory=list)
    first_page: int = 1
    last_page: int = 1
    role: str = "main"
    read_default: bool = True


@dataclass(slots=True)
class Identity:
    title: str = ""
    author: str = ""
    aliases: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Facts:
    """Values read from the PDF container, not from its rendered pages."""

    pages: int = 0
    encrypted: bool = False
    info: dict[str, str] = field(default_factory=dict)
    xmp: str = ""
    outline: list[dict] = field(default_factory=list)
    page_labels: list[str | None] = field(default_factory=list)
    page_sizes: dict[str, int] = field(default_factory=dict)


@dataclass(slots=True)
class Typography:
    body_size: float = 10.0
    spacing: float = 14.0
    margin_left: float = 0.0
    margin_right: float = 0.0
    band_top: float = 0.0
    band_bottom: float = 0.0


@dataclass(slots=True)
class Document:
    source: str
    facts: Facts
    pages: list[Page]
    images: dict[str, Image] = field(default_factory=dict)
    identity: Identity = field(default_factory=Identity)
    typography: Typography = field(default_factory=Typography)
    blocks: list[Block] = field(default_factory=list)
    # Table and figure rects read by liteparse, per page, before the block stages
    parser_blocks: dict[int, list[dict]] = field(default_factory=dict)
    sections: list[Section] = field(default_factory=list)
    toc: list[dict] = field(default_factory=list)
    assets: list[Asset] = field(default_factory=list)
    manifest: dict = field(default_factory=dict)
