# airbook prototype

PDF to a structured, reflowable book for a mobile reader.

Desktop Python preprocessing. It reads a PDF, decides what each page is, removes
running heads and page numbers, rebuilds paragraphs and headings, and writes
`book.json` plus an `assets/` folder that a reader app can import.

## Run

Run from `prototype/`, which is where the package lives.

```powershell
cd prototype
.\.venv\Scripts\python -m airbook build "test_pdf\Dune by Frank Herbert.pdf"
.\.venv\Scripts\python -m airbook report "test_pdf\UX101 2nd edition.pdf" --pages 1-12
.\.venv\Scripts\python -m airbook eval
.\.venv\Scripts\python -m airbook clear "test_pdf\Dune by Frank Herbert.pdf"
```

The parse is cached beside the PDF in `.airbook-cache`, so every run after the
first is fast. `clear` drops it. Add `--ocr never` to skip OCR entirely.

## Stages

| Module | Does |
|---|---|
| `probe.py` | title, author, outline and page labels from the PDF container |
| `ingest.py` | liteparse parse to lines, with liteparse's own OCR verdict |
| `pages.py` | one kind per page: cover, title, copyright, toc, blank, dedication, epigraph, scan, content |
| `margins.py` | body typography, running heads and page numbers learned per document |
| `blocks.py` | reading order, paragraph runs, headings, tables |
| `flow.py` | paragraphs stitched across page breaks, chapters, sections |
| `outline.py` | outline as evidence, then the reading list |
| `assets.py` | cover and figures written beside the book |
| `write.py` | `book.json` and a debug `book.md` |

Nothing hardcodes a paper size, a font size or a book name. Stage 3 measures the
book and every later stage uses those numbers.

## Output

```
out/<book>/
  book.json     the product: pages, blocks, sections, toc, assets
  book.md       debug view of the readable sections
  assets/       cover and figure images
```

See [notes/design.md](../notes/design.md) for the exact rules of every stage.

## Known limits

- Front matter and back matter are readable by default. There is no main content
  classifier yet, by design.
- Text drawn inside an image is not read unless OCR reads the whole page.
- A hyphenated word broken at a line end is always joined, even for a genuine
  compound that happens to split there.
