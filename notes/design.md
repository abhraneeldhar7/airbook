# airbook engine, current flow

What the code does today, stage by stage.

Entry point:

```
python -m airbook build <pdf> [-o <dir>] [--ocr auto|always|never]
python -m airbook report <pdf> [--pages 1-12]
python -m airbook eval
python -m airbook clear <pdf>
```

```
doc = ingest.parse_pdf(pdf)        stage 1, the only slow stage, saved to cache
doc = probe.identity_candidates()  stage 0, title and author from the container
ingest.attach_blocks(doc)          tables read by liteparse become blocks
pages.run(doc)                     stage 2, one kind per page
margins.run(doc)                   stage 3, typography and marginalia
margins.apply_labels(doc)          printed page labels
blocks.run(doc)                    stage 4, reading order, blocks, headings
flow.run(doc)                      stage 5, stitching and sections
outline.run(doc)                   outline as evidence, then the toc
assets.run(doc, out)               stage 6, cover and figures written next to the json
write.run(doc, out)                stage 7, book.json and book.md
```

Records are plain dataclasses in `model.py`. Pages are 1-based and coordinates are
points with a top-left origin.

---

## Cache (`write.cache_dir`)

The parse is saved under `<pdf folder>/.airbook-cache/<hash>/document.json`, with
embedded images beside it. Every later stage runs against that file, so tuning
never pays for OCR twice. `airbook clear <pdf>` drops it.

---

## Stage 0, probe (`probe.py`)

Reads `/Info` and XMP through pypdf. Title and author come from the first source
that has them, in order: info, xmp, filename. Filenames lose their URLs, hashes,
years and edition markers. `aliases` holds the normalised spellings a page might
print.

---

## Stage 1, ingest (`ingest.py`)

liteparse is called with `continue_on_page_error`, `ocr_failure_fatal=False`,
`extract_blocks`, `extract_images`, `extract_text_metadata`, `include_complexity`,
`extract_content_bounds`, `dpi=200`.

Per page it keeps: text coverage, image coverage, largest image coverage, full
page image flag, garbled flag, `needs_ocr` and its reasons, column count, figure
coverage, content bounds, the PDF page label, and every line.

Lines are built from text items:

- items are sorted by baseline, then x; an item joins the previous line within
  `3.0` points of its baseline
- a baseline group splits into rows when a gap exceeds `max(8.0, 3.0 x median gap)`
- a space is inserted between words when the gap exceeds `0.15 x font height`
- `size` is the character weighted font height of the line, so one oversized
  glyph cannot turn a page number into a heading
- `bold` comes from the font name or a weight of 600 or more
- `is_ocr` and `ocr_confidence` come from the text item confidence
- OCR fragments under 0.8 confidence with two words or fewer are dropped, as is
  low confidence noise on artwork, so cover art never reaches the book as text

OCR policy. liteparse runs OCR on its own per page verdict. Pages it flags as
`needs_ocr` get one more pass with OCR forced on, and that read is kept only when
the page had no usable text before and the new text is readable. `--ocr never`
disables both passes, `--ocr always` keeps the forced one.

---

## Stage 2, pages (`pages.py`)

One kind per page, first match wins:

| kind | signal |
|---|---|
| `blank` | blank phrase, or no lines and no content bounds, or a single stray word |
| `cover` | first two pages, image coverage 0.55 or more, 30 words or fewer |
| `title` | first two pages, contains the book's own title and author, set inside a narrow measure, no rights text |
| `copyright` | first two pages, rights, ISBN, publisher, URL signals |
| `toc` | within the first 60 percent, starts with "Contents", or dotted leaders, or trailing numbers on 40 percent of lines |
| `title` | pages 3 to 4, same test as above |
| `copyright` | within the first 12 percent, imprint signals, not set as paragraphs |
| `content` | running text: long lines, dense words per line, no dotted leaders |
| `title` | pages 3 to 4, printed title with author |
| `dedication` | 60 words or fewer starting "To", "For", "In memory of" |
| `epigraph` | a short quoted passage on one or two long lines |
| `scan` | 60 words or fewer, needs OCR, under 2 percent text coverage |
| `content` | everything else |

A second title page repeating the first one becomes `front`.

---

## Stage 3, margins (`margins.py`)

Typography. Body size is the character weighted mode of line sizes. Leading is
the mode of baseline gaps between body sized long lines only, so heading space
cannot inflate it.

A line is marginal when it sits outside the block of body text (above the first
long line or below the last one) and is at least two line heights from it. Rows
shared with another margin line are ignored, so a page number set beside a
running head is judged against the text below it.

Slots group marginal lines by side, by alignment (edge or centre) and by style
(size relative to the body, bold, italic). Text never joins a slot, because page
numbers change on every page.

| role | rule |
|---|---|
| `number` | the slot's values are all numbers, at least three of them are distinct, and their steps follow the page order (step up to 4, restart allowed) |
| `watermark` | coverage 0.70 or more and about 1.4 times the body size |
| `header` / `footer` | coverage 0.15 or more |
| `content` | everything else |

Labels. The PDF's own `/PageLabels` wins because it is exact. Where it has none,
the detected number becomes `label` and `label_value`.

Removed lines stay on the page with their role, so the reader can show them again.

---

## Stage 4, blocks (`blocks.py`)

Reading order. Recursive XY-cut: split on the widest empty gutter that has at
least three lines on each side and keeps 70 percent of the lines, then recurse.
Otherwise sort by y then x.

Paragraph groups. Walking the ordered lines, a new group starts when the gap to
the previous line exceeds `1.35 x leading`, the size changes by more than 12
percent, mono or math style changes, or the indent moves by more than 1.2 body
sizes after a short line. A latestyled first line keeps taking wrapped heading
lines while the style matches and the gap stays under `0.3 x leading`.

Classification, first match wins:

| kind | rule |
|---|---|
| `code` | 80 percent of lines are mono |
| `formula` | 80 percent of lines use a math font |
| `list_item` | one line with a bullet or a number marker |
| `caption` | 120 characters or fewer, starts with Figure, Table, Plate and so on, and carries a number |
| `heading` | 14 words or fewer, 80 characters or fewer, at most 2 lines, styled larger, bold or all caps, and not ending like a sentence |
| `quote` | 2 or more lines, all italic, over 120 characters |
| `paragraph` | everything else |

Wrapped headings. Two heading blocks on consecutive baselines with the same size
and no closing punctuation are joined into one heading.

Display blocks. Three or more headings in a row are a contents or display block,
not three chapters.

Tables read by liteparse are kept in place using character offsets, and their
cells are serialised.

---

## Stage 5, flow (`flow.py`)

Stitching. A paragraph whose text does not end a sentence and which is followed
on the next page by a lowercase start is joined into one block and tagged with
every page it covers. A hyphen at a line end is repaired: `enthusi-` plus `asm`
becomes `enthusiasm`, unless the piece before the hyphen is shorter than four
letters or a known prefix, in which case the hyphen is kept. Two word sized
fragments meeting seam to seam get the space back that tight kerning swallowed,
so a tracked cover title reads as words rather than one run-on string.

Repeated headings. A heading printed more than three times is a running head, so
it becomes a paragraph on body pages.

Sections. A section starts at a heading on a body page whose kind is `content`.
A page is never a section. Front matter runs from page 1 to the page before the
first chapter.

---

## Stage 6, outline (`outline.py`)

Outline entries are exact evidence.

- a section whose title matches an outline title takes its depth
- a section with no title of its own takes the title of the nearest outline
  chapter that starts within two pages of it
- titles already found on the page are never overwritten

The reading list (`toc`) is every readable section with its page and printed
label.

---

## Stage 7, assets (`assets.py`)

The cover is written from the first page's embedded image when that image is
clean, otherwise the page is rendered at 150 dpi.

A figure is an embedded image between 2 and 90 percent of the page area, not
repeated more than twice, and not the cover. Pages that hold figures are
rendered once. Every block overlaps the figure it belongs to and carries its path.

---

## Stage 8, write (`write.py`)

`book.json` holds: schema, source, title, author, aliases, manifest, pages (with
kind, source, label and chrome text), blocks (with page span, section, kind,
text, bbox, table rows, asset), sections, toc and assets.

`book.md` is a debug view of the readable sections.

---

## Not implemented

- no main content classifier, so front matter and back matter stay readable
- no printed contents page parsing or page number mapping
- no region OCR for text inside an image
- no watermark removal beyond role marking
- no multi-column table reconstruction beyond liteparse cells
- no verse, footnote tying, or inline emphasis

## Reference measurements

| book | pages | sections | notes |
|---|---|---|---|
| Dune | 579 | 37 | cover, toc, title, 3 pages OCR, 4 assets |
| UX101 | 164 | 254 | 120 page numbers, 33 figures, 0 outline |
| Dorian Gray | 182 | 21 | 173 page numbers detected |
| The Joy of UX | 66 | 53 | running heads found, 38 outline levels |
| Don't Make Me Think | 257 | 141 | 109 outline levels |
| C++ For Dummies | 432 | 405 | 345 outline levels, repeated heads demoted |
| Project Hail Mary | 523 | 29 | title pages that are scans |

`python -m airbook eval` checks the hand labelled pages in `tests/labels.json`
and prints these numbers. Two labels still differ and both are known: Dune
page 5 is a title page inside a full page scan, and UX101 page 2 carries the
title and its rights on one page, which the imprint rules claim first.

All 19 PDFs in `test_pdf` analyse without an exception, from 7 to 1000 pages.

## Files

```
prototype/airbook/model.py    records shared by every stage
prototype/airbook/measure.py  text measurements and normalisation
prototype/airbook/probe.py    stage 0
prototype/airbook/ingest.py   stage 1
prototype/airbook/pages.py    stage 2
prototype/airbook/margins.py  stage 3
prototype/airbook/blocks.py   stage 4
prototype/airbook/flow.py     stage 5
prototype/airbook/outline.py  stage 6
prototype/airbook/assets.py   stage 7
prototype/airbook/write.py    stage 8
prototype/airbook/clean.py    text joining and dehyphenation
prototype/airbook/pipeline.py stage order
prototype/airbook/__main__.py command line
prototype/airbook/eval.py     labelled page check
prototype/tests/labels.json   the labels
```
