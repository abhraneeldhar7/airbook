"""In-memory records for one document.

Everything the pipeline does happens on these objects. Nothing is written to disk until step 7.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class Line:
    id: str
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
    role: str = "content"

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h


@dataclass(slots=True)
class Block:
    id: str
    page: int
    kind: str
    text: str
    bbox: tuple[float, float, float, float]
    lines: list[str] = field(default_factory=list)
    level: int | None = None
    size: float = 0.0
    bold: bool = False
    role: str = "content"
    pages: list[int] = field(default_factory=list)
    section: str | None = None
    marks: list[dict] = field(default_factory=list)
    asset: str | None = None


@dataclass(slots=True)
class Page:
    index: int
    source_page: int
    width: float
    height: float
    lines: list[Line] = field(default_factory=list)
    blocks: list[Block] = field(default_factory=list)
    hints: list[dict] = field(default_factory=list)
    label: str | None = None
    label_value: int | None = None
    kind: str = "content"
    empty: bool = False


@dataclass(slots=True)
class Section:
    id: str
    title: str | None
    level: int
    blocks: list[str] = field(default_factory=list)
    first_page: int = 0
    last_page: int = 0
    parent: str | None = None
    role: str = "main"
    read_default: bool = True
    confidence: float = 1.0


@dataclass(slots=True)
class Book:
    pages: list[Page]
    meta: dict = field(default_factory=dict)
    sections: list[Section] = field(default_factory=list)
    toc: list[dict] = field(default_factory=list)
    assets: list[dict] = field(default_factory=list)
