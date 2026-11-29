"""Command line.

    python -m airbook build <pdf> [-o <dir>] [--ocr auto|always|never]
    python -m airbook report <pdf> [--pages 1-12]
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from . import assets, pipeline, write


def cmd_build(args: argparse.Namespace) -> int:
    started = time.time()
    out = Path(args.out) if args.out else Path(__file__).resolve().parent.parent / "out" / Path(args.pdf).stem
    doc = pipeline.build(args.pdf, out, ocr=args.ocr)
    print(f"title     {doc.identity.title!r}  author {doc.identity.author!r}")
    print(f"sections  {len(doc.sections)}  blocks {len(doc.blocks)}  assets {len(doc.assets)}")
    print(f"outline   {doc.manifest.get('outline')}  ocr pages {len(doc.manifest.get('ocr_pages', []))}")
    print(f"output    {out}")
    print(f"seconds   {time.time() - started:.1f}")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    started = time.time()
    doc = pipeline.analyse(pipeline.load(args.pdf, ocr=args.ocr))
    low, _, high = args.pages.partition("-")
    first, last = int(low), int(high or low)
    kinds: dict[str, int] = {}
    for page in doc.pages:
        kinds[page.kind] = kinds.get(page.kind, 0) + 1
    print(f"title     {doc.identity.title!r}  author {doc.identity.author!r}")
    print(f"pages     {len(doc.pages)}  kinds {kinds}")
    print(f"body      size {doc.typography.body_size}  spacing {doc.typography.spacing}")
    block_kinds: dict[str, int] = {}
    for block in doc.blocks:
        block_kinds[block.kind] = block_kinds.get(block.kind, 0) + 1
    print(f"blocks    {block_kinds}")
    print(f"sections  {len(doc.sections)}  outline {doc.manifest.get('outline')}")
    for page in doc.pages:
        if not first <= page.number <= last:
            continue
        print(f"\n-- page {page.number} [{page.kind}/{page.source}] label {page.label}")
        for line in page.lines:
            if line.role != "content":
                print(f"   {line.role:8} {line.text[:70]}")
    print(f"\nseconds   {time.time() - started:.1f}")
    return 0


def cmd_clear(args: argparse.Namespace) -> int:
    write.cache_dir(args.pdf).unlink(missing_ok=True)
    print("cleared")
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    from . import eval as evaluate

    return evaluate.main()


def main() -> int:
    parser = argparse.ArgumentParser(prog="airbook")
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="run every stage and write the book")
    build.add_argument("pdf")
    build.add_argument("-o", "--out")
    build.add_argument("--ocr", choices=("auto", "always", "never"), default="auto")
    build.set_defaults(func=cmd_build)

    report = sub.add_parser("report", help="analyse and print lines for a page range")
    report.add_argument("pdf")
    report.add_argument("--pages", default="1-1")
    report.add_argument("--ocr", choices=("auto", "always", "never"), default="auto")
    report.set_defaults(func=cmd_report)

    clear = sub.add_parser("clear", help="drop the saved parse for one file")
    clear.add_argument("pdf")
    clear.set_defaults(func=cmd_clear)

    evaluate = sub.add_parser("eval", help="check page labels from tests/labels.json")
    evaluate.set_defaults(func=cmd_eval)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
