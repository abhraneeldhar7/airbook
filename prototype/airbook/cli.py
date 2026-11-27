"""airbook command line: convert a PDF, dump the result."""

import argparse
import json
import sys

from . import container
from .extract import UnsupportedPDF
from .pipeline import convert


def main(argv=None):
    parser = argparse.ArgumentParser(prog="airbook")
    commands = parser.add_subparsers(dest="command", required=True)

    convert_command = commands.add_parser("convert", help="PDF to .airbook")
    convert_command.add_argument("source")
    convert_command.add_argument("-o", "--output")

    dump_command = commands.add_parser("dump", help="print the container")
    dump_command.add_argument("book")
    dump_command.add_argument("--section", type=int)
    dump_command.add_argument("--md", action="store_true", help="readable text, reading order")

    args = parser.parse_args(argv)
    if args.command == "convert":
        return _convert(args)
    return _dump(args)


def _convert(args):
    try:
        result = convert(args.source, args.output)
    except UnsupportedPDF as error:
        print(f"unsupported: {error}", file=sys.stderr)
        return 2
    except FileNotFoundError as error:
        print(f"missing: {error.filename}", file=sys.stderr)
        return 2
    print(f"wrote {result['output']}")
    print(f"{result['pages']} pages, {result['sections']} sections, "
          f"{result['blocks']} blocks, {result['figures']} figures, {result['seconds']}s")
    print("metrics " + json.dumps({key: round(value, 2)
                                   for key, value in result["metrics"].items()}))
    return 0


def _dump(args):
    manifest, sections, assets = container.read(args.book)
    if args.md:
        print(_markdown(manifest, sections))
        return 0
    if args.section:
        section = sections[args.section - 1]
        print(json.dumps(section, ensure_ascii=False, indent=1))
        return 0
    manifest = dict(manifest)
    manifest["assets"] = len(assets)
    print(json.dumps(manifest, ensure_ascii=False, indent=1))
    return 0


def _markdown(manifest, sections):
    lines = []
    for number, section in enumerate(sections, start=1):
        lines.append(f"\n# [{number}] {section['title']}  ({section['role']})")
        for block in section["blocks"]:
            kind = block["type"]
            if kind == "heading":
                lines.append("#" * (block["level"] + 1) + " " + block["text"])
            elif kind == "p":
                lines.append(block["text"])
            elif kind == "divider":
                lines.append(f"[divider] {block['text']}")
            elif kind == "figure":
                lines.append(f"[figure {block['asset']}]")
            elif kind == "folio":
                lines.append(f"[folio {block['label']}]")
        lines.append("")
    return "\n".join(lines)
