# airbook engine, current flow

What the code does today, step by step, with the exact rules and thresholds as written.

Entry point: `prototype\.venv\Scripts\python.exe prototype\build.py build <pdf> [-o <dir>] [--ocr]`

```python
book = parse_book(pdf, ocr)
furniture(book)
blocks(book)
structure(book)
compose(book)
labels(book)
write(book, out)
```

One process, one `Book` object in memory, mutated in place. Nothing touches disk until `write`.

---

## Records (`prototype/airbook/book.py`)

```
Book      pages[], sections[], toc[], assets[], meta{}
Page      index, source_page, width, height, lines[], blocks[], hints[], label, label_value, kind, empty
Line      id, page, text, x, y, w, h, size, bold, italic, mono, math, role
Block     id, page, kind, text, bbox, lines[], level, size, bold, role, pages[], section, marks[], asset
Section   id, title, level, blocks[], first_page, last_page, parent, role, read_default, confidence
```

Values actually produced:

```
line.role     content, number, header, footer
block.kind    paragraph, heading, quote, list_item, note, caption, code, formula, figure, table
block.role    content, furniture
section.role  main, front_matter, back_matter, reference, artifact
page.kind     title, copyright, toc, dedication_epigraph, divider, section_start, content, blank
```

---

## Step 1, parse (`parse.py`)

liteparse is called once:

```
ocr_enabled=ocr, extract_blocks=True, extract_text_metadata=True,
extract_images=False, output_format=json, quiet=True
```

Per page:

1. `Page` is created with a 0 based `index` and the 1 based `source_page`.
2. Words become lines:
   - items sorted by `(round(y, 1), x)`
   - an item joins the previous line when `abs(y - line_y) <= 3.0`
   - a space is inserted between words when the gap exceeds `0.15 * font_height`
3. A row splits into separate lines when one gap exceeds `max(8.0, 3.0 * median positive gap)`.
4. Line facts:
   - `size` is the **max** `font_height` on the line. liteparse reports `font_size` as `1.0`
     everywhere, so it is never used.
   - `bold`, `italic`, `mono`, `math` are true when more than half the characters come from a font
     name matching those patterns.
5. Reading order, via `_columns()`:
   - multi column requires all of: at least 8 lines, two x clusters each holding at least
     `max(3, 20%)` of the lines, cluster starts 40 pt apart or more, at least `max(4, 15%)` lines
     per side, at most 10% of left lines crossing the right cluster start, at least 25% of the
     characters per side, median line width at least 25% of page width on both sides, and at least
     30% vertical overlap between the sides.
   - when multi column: order by band, then column, then y. A line wider than 55% of the page
     starts a new band and separates columns above and below it.
   - otherwise: sort by `(y, x)`.
6. `hints` keeps only the parser's `table` and `figure` blocks: bbox, text, row count, and up to 4
   rows of cell text.
7. `page.empty = not lines`.

Reference file: 182 pages, 6119 lines, 4 empty pages, 0 multi column pages.

---

## Step 2, furniture (`furniture.py`)

Whole book, counting only, no word lists. Stores `book.meta["typography"]`.

1. **Typography**
   - `body_size`: char weighted mode of `line.size` over lines with 20 or more characters
   - `margin`: mode of `line.x` among body lines (within 12% of body size)
   - `spacing`: mode of `round(gap)` between consecutive body lines on a page
   - `band`: 5th percentile of per page body line tops, 95th percentile of per page body bottoms
2. **Candidates**: lines above the band top minus 2, below the band bottom plus 2, or within 8 pt
   of the page edge.
3. Each candidate gets a `zone` (top or bottom half), an x `bucket` (20 pt) and a `norm`
   (lowercased, digits to `#`, punctuation stripped). A line that is entirely digits or roman
   numerals gets `norm = "#"` and one token; otherwise every digit run in the line becomes a
   positional token.
4. **Run detection**, run twice, once on even pages and once on odd pages:
   - group by `(zone, bucket, norm)`, drop groups under 3
   - split into runs of consecutive pages, tolerating gaps of up to 2 pages
   - a run marks all its lines only when it spans **10 or more pages** with coverage **0.65 or
     more**
   - marked lines get role `number` if `norm == "#"`, else `header` or `footer` by zone
5. **Page numbers** are found separately from the run rule. Candidates are grouped by
   `(zone, norm)`. Every token position is tried: a run is kept when the value increases by exactly
   the page step (`step <= 3`) for **3 or more** pages. Runs are ordered by standalone numbers
   first, then by length, and the first assignment wins per page. The matched line is marked
   `number` and the page gets `label` (printed text) and `label_value`.
6. Every line gets its `role`, defaulting to `content`.
7. `page.empty` when no content lines remain. `page.kind` becomes `divider` with 1 to 12 content
   words, `empty` when empty, otherwise `content`.

Reference file: 174 furniture lines, 173 labels (`i` to `xii`, then `1` to `164`), 4 empty, 3
dividers. Technical file: 685 footer lines, with page numbers read from inside footers.

---

## Step 3, blocks (`blocks.py`)

Per page, using `body`, `margin`, `spacing` from step 2.

1. Furniture lines become kind `paragraph` with role `furniture`.
2. Content lines are tagged in order, first match wins:
   - `code` when mono
   - `formula` when math font
   - `heading` when `size >= body * 1.12`
   - `note` when `size < 0.9 * body` and the line is in the bottom 40% of the page
   - `caption` when short (80 chars or fewer, 75% text width or less) and starts with `Figure`,
     `Fig.`, `Table`, `Plate`, `Illustration` or `Map`
   - `heading` when short and all caps
   - `heading` when short, bold, and there is a gap of `0.5 * spacing` above or the text is numbered
     (`7.2.3 ...`)
   - `heading` when short, with a gap above, numbered, and `size >= 0.95 * body`
   - `quote` when `x >= margin + 2 * spacing - 1`
   - `list_item` when it starts with `-`, `*`, a bullet, `1.` or `a)`
   - otherwise `paragraph`
3. Paragraph grouping: a new paragraph starts when `x >= margin + 0.5 * spacing`, or when the
   previous line was shorter than 60% of text width and the new line starts at the margin. Lines
   sharing a non paragraph tag merge into one block.
4. A `quote` or `list_item` run of one line is demoted to `paragraph`.
5. Block text joins its lines with spaces, dropping a hyphen when the next line starts lowercase.
6. A block is italic marked only when every one of its lines is italic.
7. Parser hints become blocks with their own bbox:
   - `table` accepted when there are 2 or more rows, 2 or more cells per row, height at least
     `1.5 * spacing`, width at least 25% of the page, and the cells do not read as flowing prose
   - `figure` accepted when its area is between 4% and 95% of the page
8. Blocks sorted by `(y, x)`, ids `b<page>_<n>`.

---

## Step 4, structure (`structure.py`)

1. **Printed contents.** An entry is a content line shaped `title + space + number`, or a visual row
   whose last line is a number and whose rest forms a title. A page becomes `toc` when it is in the
   first `min(40, max(6, 10% of pages))`, has at least 4 unique title/page pairs, and those pairs
   are at least half of its content lines. Headings on a `toc` page are demoted to `paragraph`.
2. **Levels**: headings grouped by `round(size, 1)` alone, sorted largest first, assigned levels 1
   to 4. A heading starting with a number takes `dot count + 1` instead, capped at 4.
3. **Sections**, walking pages and blocks in order:
   - a `toc` page becomes its own section titled `Contents`
   - furniture blocks are skipped
   - a heading opens a section, closing open sections with level `>=` its own, and records `parent`
   - other blocks attach to the current section; content before the first heading creates an
     untitled `s000`
4. **TOC output**: sections with a title at level 3 or higher, with page and id.
5. **Cross check** in `book.meta["toc_check"]`: printed titles matched to section titles, offsets
   counted. Under 3 matches gives `insufficient`, 80% or more agreement gives
   `pass offset=N matched=M`, otherwise `mismatch`.

Reference file: 25 sections, 1 contents page, `pass offset=0 matched=3`.

---

## Step 5, compose (`compose.py`)

Joins paragraphs a page break split, walking each section's blocks in order. Two blocks merge when
all hold:

- both `paragraph`, both role `content`
- different pages
- previous text does not end in `.` `!` `?` `:` `;` `"` `'` `)` `]`
- next text starts lowercase or with a digit, or starts with `-`, or its first word is in the
  continuation list (`and`, `or`, `but`, `the`, `that` ... 34 words)

On merge the trailing hyphen is dropped when the next character is lowercase, `pages` is unioned,
bboxes united, and the absorbed block is removed from its page.

Reference file: 105 merges.

---

## Step 6, labels (`labels.py`)

Rules only. No model runs.

1. **Page kinds**, first match wins:
   - `blank` when empty
   - `toc` kept
   - `title` for page index 0
   - `copyright` when the page matches `isbn|copyright|published by|all rights reserved|printed in`
     (plus the copyright sign) and has under 250 words
   - `divider` with 12 words or fewer
   - `section_start` when the page contains a heading
   - otherwise `content`
   - a `content` page directly after a `toc` page with under 60 words becomes
     `dedication_epigraph`
2. **Section roles**, first match wins:
   - `artifact` when the first page is `toc`
   - `reference` when the title matches `notes?|bibliograph|references?|works cited|further
     reading|glossary` or the word `index`
   - `back_matter` or `front_matter` by position when the first page is a `divider`
   - `front_matter` when the first page is `title` or `copyright`
   - `front_matter` or `back_matter` by position when the title matches
     `contents|acknowledg|preface|foreword|introduction|about this edition|textual
     notes|dedicat|epigraph`, split at 50% of the section list
   - `front_matter` for the first section when within the first 10%
   - otherwise `main`
3. `read_default` is false when the first page is `title`, `copyright`, `toc` or `divider`, or the
   role is `reference`, `artifact` or `back_matter`. Everything else is readable.
4. `confidence` stays 1.0.

---

## Step 7, write (`write.py`)

1. **Figure assets.** Every `figure` block with role `content` has its page rendered once at 200
   dpi. The block is cropped using the page point to pixel scale, with 4 pt padding, to
   `assets/<book>/a<page>_<n>.png`. The block records its `asset` path. A caption is taken from the
   next `caption` block when it is within the next two blocks. No other page is rendered.
2. **JSON**, `<book>.json`:
   - `schema`, `meta` (source, pages, toc_check, typography, engine)
   - `pages` (index, source_page, width, height, label, label_value, kind, empty, block ids)
   - `blocks` (kind, role, text, pages, section, level, bbox, asset, marks)
   - `sections` (id, title, level, role, read_default, first_page, last_page, parent, block ids)
   - `toc`, `assets`
3. **Markdown**, `<book>.md`, debug view only:
   - a section with `read_default = false` becomes one HTML comment
   - readable sections print their heading, then each content block: code fenced, quotes prefixed,
     formulas in `$$`, figures embedded from their asset, tables as `[table]`, text otherwise
   - every block is preceded by `<!-- p<page> <kind> -->`

---

## Tables

Tables are validated blocks with a bbox and empty text. Cell rows exist only in `page.hints` while
processing and are not written. No table image is cropped.

---

## Not implemented

Stated so this document matches the code:

- No probe stage. Encrypted or corrupt PDFs raise from liteparse.
- No OCR support beyond passing the flag. No rotation, spread or orientation handling.
- No PDF outline or structure tree reading.
- No models, labeler, training script, evaluation script, golden set or tests.
- No verse kind. No watermark detection. Inline emphasis only as whole block italic.
- No `.airbook` container. Output is the JSON plus an `assets/` folder.
- Figures come only from the parser's figure blocks. Embedded images it does not label are lost.

---

## Reference measurements

`the_picture_of_dorian_gray.pdf`, 182 pages, about 1.0 s:

```
lines            6119, 4 empty pages, 0 multi-column pages
typography       size 10.8, margin 158.6, spacing 14.0, band (146, 647)
furniture        174 lines
labels           173 pages, i..xii then 1..164
dividers         3
blocks           1453 (31 heading, 1395 paragraph, 15 quote, 12 note)
sections         25 (5 front_matter, 1 artifact, 3 reference, 14 main, 2 back_matter)
contents check   pass offset=0 matched=3
merges           105
assets           0
```

`Hands-On_Machine_Learning_...pdf`, 851 pages, about 7 s:

```
lines            26500, 18 empty pages
typography       size 10.5, margin 72.0, spacing 13.0
furniture        685 lines, page numbers read from inside footers
labels           685 pages
blocks           11168 (732 heading, 7773 paragraph, 1068 code, 457 quote, 429 note,
                         301 figure, 203 caption, 125 list_item, 60 table, 20 formula)
sections         631
contents check   pass offset=0 matched=311
```

`e-Commerce Website Creation- Step by Step Guide.pdf`, 7 pages:

```
sections         12 (2 front_matter, 10 main)
assets           5 cropped figures
```

---

## Files

```
prototype/build.py             cli: parse, furniture, blocks, structure, build
prototype/viewer.py            debug html, page image beside blocks
prototype/airbook/book.py      records
prototype/airbook/parse.py     step 1
prototype/airbook/furniture.py step 2
prototype/airbook/blocks.py    step 3
prototype/airbook/structure.py step 4
prototype/airbook/compose.py   step 5
prototype/airbook/labels.py    step 6
prototype/airbook/write.py     step 7
```
