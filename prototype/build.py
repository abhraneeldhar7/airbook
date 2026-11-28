"""Command line for the engine.

Run from the repo root:

    python prototype/build.py parse prototype/test_pdf/book.pdf
"""

from __future__ import annotations

import argparse
import re
import time
from collections import Counter
from pathlib import Path
from statistics import median

from airbook import blocks, compose, furniture, labels, parse_book, structure, write

PAGE_NUMBER = re.compile(r"^[0-9ivxlcdm]+$", re.IGNORECASE)


def cmd_parse(args: argparse.Namespace) -> int:
    started = time.time()
    book = parse_book(args.pdf, ocr=args.ocr)
    seconds = time.time() - started

    per_page = [len(page.lines) for page in book.pages]
    total = sum(per_page)
    empty = [page.index for page in book.pages if page.empty]

    numbered = 0
    y_values: Counter[int] = Counter()
    for page in book.pages:
        if not page.lines:
            continue
        last = page.lines[-1]
        if PAGE_NUMBER.match(last.text.strip()):
            numbered += 1
            y_values[round(last.y)] += 1

    sizes: Counter[float] = Counter()
    for page in book.pages:
        for line in page.lines:
            sizes[line.size] += len(line.text)

    print(f"file       {Path(args.pdf).name}")
    print(f"pages      {len(book.pages)}")
    print(f"lines      {total}   median {median(per_page):.0f} per page")
    print(f"empty      {len(empty)}  {empty}")
    print(f"numbered   {numbered} pages whose last line looks like a page number")
    print(f"number y   {dict(y_values.most_common(5))}")
    print(f"sizes      {sizes.most_common(5)}")
    print(f"seconds    {seconds:.2f}")
    return 0


def cmd_furniture(args: argparse.Namespace) -> int:
    started = time.time()
    book = parse_book(args.pdf, ocr=args.ocr)
    stats = furniture(book)
    seconds = time.time() - started

    labels = [(page.index, page.label) for page in book.pages if page.label]
    sample = labels[:3] + labels[-3:] if len(labels) > 6 else labels
    empty = [page.index for page in book.pages if page.empty]
    dividers = [page.index for page in book.pages if page.kind == "divider"]

    print(f"file       {Path(args.pdf).name}")
    print(f"pages      {len(book.pages)}")
    print(f"body       size {stats['body_size']}  margin {stats['body_margin']}  spacing {stats['spacing']}")
    print(f"band       {tuple(round(v) for v in stats['band'])}")
    print(f"furniture  {stats['furniture_lines']} lines  long non-number {stats['long_furniture']}")
    print(f"labels     {stats['labelled_pages']} pages  sample {sample}")
    print(f"empty      {len(empty)} {empty}")
    print(f"divider    {len(dividers)} {dividers[:10]}")
    print(f"seconds    {seconds:.2f}")
    return 0


def cmd_blocks(args: argparse.Namespace) -> int:
    started = time.time()
    book = parse_book(args.pdf, ocr=args.ocr)
    furniture(book)
    stats = blocks(book)
    seconds = time.time() - started

    headings = [(block.page, block.level, block.text[:50]) for page in book.pages for block in page.blocks if block.kind == "heading"]
    print(f"file       {Path(args.pdf).name}")
    print(f"blocks     {stats['blocks']}  {stats['kinds']}")
    print(f"headings   {stats['headings']}  sample {[(h[0], h[2]) for h in headings[:4]]}")
    print(f"seconds    {seconds:.2f}")
    return 0


def cmd_structure(args: argparse.Namespace) -> int:
    started = time.time()
    book = parse_book(args.pdf, ocr=args.ocr)
    furniture(book)
    blocks(book)
    stats = structure(book)
    seconds = time.time() - started

    print(f"file       {Path(args.pdf).name}")
    print(f"sections   {stats['sections']}  levels {stats['levels']}")
    print(f"toc        {stats['toc_entries']} entries")
    print(f"printed    {stats['printed_contents_pages']} contents pages")
    print(f"check      {stats['toc_check']}")
    print(f"seconds    {seconds:.2f}")
    for section in book.sections[:12]:
        print(f"  {section.id} L{section.level} p{section.first_page:4d} {str(section.title)[:60]}")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    started = time.time()
    book = parse_book(args.pdf, ocr=args.ocr)
    furniture(book)
    blocks(book)
    structure(book)
    composed = compose(book)
    labelled = labels(book)
    written = write(book, args.out)
    seconds = time.time() - started

    print(f"file       {Path(args.pdf).name}")
    print(f"pages      {len(book.pages)}")
    print(f"sections   {len(book.sections)}  roles {labelled['section_roles']}")
    print(f"pages kind {labelled['page_kinds']}")
    print(f"merges     {composed['merges']}")
    print(f"toc        {len(book.toc)} entries  check {book.meta.get('toc_check')}")
    print(f"assets     {written['assets']}")
    print(f"json       {written['json']}  {written['bytes']} bytes")
    print(f"markdown   {written['markdown']}")
    print(f"seconds    {seconds:.2f}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="airbook")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("parse", help="extract pages and lines, print measurements")
    p.add_argument("pdf")
    p.add_argument("--ocr", action="store_true")
    p.set_defaults(func=cmd_parse)

    f = sub.add_parser("furniture", help="mark headers, footers and page numbers, print measurements")
    f.add_argument("pdf")
    f.add_argument("--ocr", action="store_true")
    f.set_defaults(func=cmd_furniture)

    b = sub.add_parser("blocks", help="build paragraphs, headings and other blocks")
    b.add_argument("pdf")
    b.add_argument("--ocr", action="store_true")
    b.set_defaults(func=cmd_blocks)

    s = sub.add_parser("structure", help="build heading levels, sections and the toc")
    s.add_argument("pdf")
    s.add_argument("--ocr", action="store_true")
    s.set_defaults(func=cmd_structure)

    build = sub.add_parser("build", help="run the pipeline and write json plus markdown")
    build.add_argument("pdf")
    build.add_argument("-o", "--out", default=str(Path(__file__).resolve().parent / "out"))
    build.add_argument("--ocr", action="store_true")
    build.set_defaults(func=cmd_build)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
