"""Pipeline: PDF in, .airbook out."""

import os
import time

from . import assets, container, extract, measure, pages as pages_stage, read, sections


def convert(source, output=None):
    started = time.time()
    output = output or os.path.splitext(source)[0] + ".airbook"

    document = extract.extract(source)
    metrics = measure.measure(document)
    page_blocks, labels = pages_stage.rebuild(document, metrics)
    cropped = assets.collect(source, document.pages)
    reading = read.read(page_blocks, metrics, document.pages)
    book = sections.split(document, reading, labels)
    manifest = container.manifest(source, document, metrics, book, labels)
    container.write(output, manifest, book, cropped)

    return {
        "output": output,
        "pages": document.page_count,
        "sections": len(book),
        "blocks": sum(len(section.blocks) for section in book),
        "figures": len(cropped),
        "metrics": metrics,
        "seconds": round(time.time() - started, 2),
    }


def summary(result):
    names = ", ".join(f"{section.title} ({section.role})" for section in result.get("book", []))
    lines = [
        f"wrote {result['output']}",
        f"{result['pages']} pages, {result['sections']} sections, "
        f"{result['blocks']} blocks, {result['figures']} figures, {result['seconds']}s",
        "metrics: " + ", ".join(f"{key}={value}" for key, value in result["metrics"].items()),
    ]
    return "\n".join(lines)
