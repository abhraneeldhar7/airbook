# airbook prototype

PDF to a reflowable book container. Born-digital PDFs with a real text layer only.
No OCR, no encrypted files, no renderer.

## Run

```powershell
cd prototype
.\.venv\Scripts\python -m airbook convert test_pdf\the_picture_of_dorian_gray.pdf -o out\dorian.airbook
.\.venv\Scripts\python -m airbook dump out\dorian.airbook              # manifest and section list
.\.venv\Scripts\python -m airbook dump out\dorian.airbook --section 5  # one section as blocks
.\.venv\Scripts\python -m airbook dump out\dorian.airbook --md         # plain reading order, for checking
```

## Stages

| Module | Does |
|---|---|
| `extract.py` | PDF to evidence: lines with position and size, images, outline, page labels |
| `measure.py` | Measures the book: body size, leading, indent, columns, how far a folio sits from text |
| `pages.py` | Order lines into blocks, mark running heads and folios, recover printed page numbers |
| `assets.py` | Crop figures from the source PDF |
| `read.py` | Blocks to typed blocks: heading, p, verse, figure, folio. Paragraphs, page-break joins |
| `sections.py` | Chapters and front, body, back matter |
| `container.py` | Write and read `.airbook` |

Nothing hardcodes absolute sizes. Stage 2 measures the book, and later stages use
those numbers, which is what keeps the parser honest across different layouts.

## Container

```
book.airbook         zip
  manifest.json      schema, source hash, meta, pagination, toc, section index
  sections/NNNN.json sections with typed blocks
  assets/*.png
```

## Known limits

- Hyphen handling is heuristic. A word split at a line end merges, but a compound
  like "West-End" split across lines becomes "WestEnd", and a compound that ends
  a line can lose a space. Rare, and marked for a later pass.
- Verse detection only applies to whole blocks; single lines of poetry that wrap
  are read as prose.
- Nested lists, footnotes and tables are not distinguished yet.
- No ToC resolution yet. Printed numbers are recovered, but nothing links to them.
