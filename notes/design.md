# airbook engine

The complete pipeline, from a PDF file to the data an app can render.

This document is the specification. It answers: what goes in, what comes out, what every stage
does, why, what it needs, and how we know it worked.

---

## 1. Scope

**In:** one PDF, local, no network.

**Out:** one `.airbook` file. A zip containing:

```
manifest.json     schema version, source hash, engine version, model versions, stats, confidence
book.json         pages, blocks, sections, toc, assets
assets/           cropped figures and table images
```

**Not in scope:** the reader UI, themes, font sizes, text to speech, AI lookup on words,
any conversion to EPUB or DOCX.

**Hard rules**

1. Nothing is deleted. Every line the extractor found is either in the book model as content, or
   marked with a role that tells the reader not to show it by default.
2. Ambiguity is recorded, not resolved silently. Every semantic decision carries a confidence.
3. When unsure, show. Hiding real prose is a failure. Showing an extra preface is not.
4. The same input produces the same output. No randomness, no network, no time dependence.

---

## 2. Ground truth: what the extractor actually hands us

Measured on `the_picture_of_dorian_gray.pdf` (182 pages). These facts drive the whole design, so
they come before the pipeline.

| Field | Reality | Consequence |
|---|---|---|
| `font_size` | `1.0` on every text item in the entire book | ignore it |
| `font_height` | the real rendered size: 13.92 heading, 10.80 body, 8.88 endnotes, 6.00 note numbers | this is the size signal |
| `font_name` | family plus style, for example `Garamond-Bold`, `Garamond-Italic`, `GaramondThree-SC` | weight and emphasis come from here |
| `text_items` | one item per **word**, not per line. 129 items for one page | we build lines ourselves |
| `blocks[].bbox` | object `{x, y, width, height}`, not an array | adapt, never assume |
| `blocks` | silently drop short isolated lines. Page numbers are not blocks on 162 of 182 pages | furniture works on lines |
| `blocks[].text` | mixed markup: `*italics*`, `<sup>1</sup>`, `<sub>5</sub>` | parse into plain text plus marks |
| `blocks[].kind` | has false positives: 2 invented tables and 1 invented list item in a book with none | treat as a hint, verify against geometry |
| `pages[].page` | 1-based, while the array index is 0-based | keep our own 0-based index + source page |
| `pages[].text` | justification artifacts, `summer     wind    stirred` | ignore, use blocks and lines |

Structural facts from the same book:

- Body lines start at x=158.6. Paragraph first lines start at x=173.0 (indent 14.4). Block quotes
  start at x=194.6 (indent 36.0). Line spacing is 14.0.
- Page numbers sit at y=674 (arabic, 162 pages) and y=671 (roman, 12 pages), centered at x=300.
  The body band ends at y=660. Fixed percentage margins would miss them.
- Four pages are empty (index 3, 17, 173, 175). Page 174 contains only `APPENDIX`.
- Physical page 18 prints page 1. Physical 99 prints 82. Physical 161 prints 144 and starts
  `ENDNOTES`. Physical 176 prints 159 and starts `PREFACE`, which is at the **back** of this book.
- The printed contents on page 2 says `Works Cited 161`, and our detected `WORKS CITED` is on
  physical 178, printed 161. That agreement is a free correctness check.
- No PDF bookmarks at all, so all structure must be inferred.

Everything below is designed so that a book with none of these quirks still works, and so that
each quirk has one place where it is handled.

---

## 3. The book model

Five record types. Every id is stable across runs as long as the input and engine version match.

### 3.1 Line

The atom. Built from word items.

```json
{
  "id": "L99_017",
  "page": 99,
  "x": 264.0, "y": 199.4, "w": 84.4, "h": 15.0,
  "text": "CHAPTER VIII",
  "size": 13.92,
  "bold": true,
  "italic": false,
  "caps": true,
  "words": 2,
  "hyphen": false,
  "zone": "body"
}
```

`size` is the maximum `font_height` of the line's items, not the median. The heading is drawn as
"C" at 13.9, "HAPTER" at 10.8, "VIII" at 13.9, so a median would report 10.8 and lose the heading.
`bold` is true when more than half the characters come from a bold font. `zone` is `body`, `top`,
`bottom` or `side`.

### 3.2 Block

The unit of reading. The reader renders blocks and never looks at lines.

```json
{
  "id": "b99_0",
  "page": 99,
  "kind": "heading",
  "level": 1,
  "role": "content",
  "text": "CHAPTER VIII",
  "marks": [],
  "bbox": [264.0, 199.4, 348.4, 214.4],
  "lines": ["L99_017"],
  "section": "s99",
  "pages": [99]
}
```

`kind` is one of `heading`, `paragraph`, `quote`, `verse`, `list_item`, `footnote`, `caption`,
`figure`, `table`, `rule`. `role` is one of `content`, `furniture`, `note`, `artifact`.

`marks` holds inline emphasis as ranges over `text`:

```json
"marks": [{"start": 0, "end": 25, "kind": "italic"},
          {"start": 40, "end": 43, "kind": "sup"}]
```

Kinds: `bold`, `italic`, `sup`, `sub`. The reader may ignore marks. The engine keeps them because
they are already in the extractor output and cost nothing.

### 3.3 Page

```json
{
  "index": 99,
  "source_page": 100,
  "width": 612.0, "height": 792.0,
  "label": "82",
  "label_value": 82,
  "label_style": "arabic",
  "kind": "chapter_start",
  "kind_confidence": 0.93,
  "blocks": ["b99_0", "b99_1", "b99_2"],
  "empty": false
}
```

`index` is 0-based and internal. `source_page` is the 1-based PDF page, kept so any tool can point
at the original file. `label` is the printed page number, which is a different thing from both.

### 3.4 Section

```json
{
  "id": "s99",
  "title": "CHAPTER VIII",
  "level": 1,
  "parent": null,
  "first_page": 99,
  "last_page": 107,
  "blocks": ["b99_0", "b99_1"],
  "role": "main",
  "read_default": true,
  "confidence": 0.91
}
```

This is the only thing navigation needs. A novel has 20 to 60 of these. It is an index over
blocks, not a copy of the book.

### 3.5 Asset

```json
{"id": "a003", "kind": "figure", "page": 44, "bbox": [72, 200, 324, 480],
 "file": "assets/a003.png", "caption": "Plate I"}
```

---

## 4. Pipeline overview

Three passes, ten stages. The split exists because a page can be decided alone, but a book cannot.

| Pass | Stage | Unit | Reads | Produces |
|---|---|---|---|---|
| A | P0 probe | book | PDF | profile: pages, OCR needs, outline, spread risk |
| A | P1 extract | page | PDF | raw page JSON + page PNG |
| A | P2 lines | page | raw page | lines + summary record |
| B | P3 survey | book | summary records | body size, margin, spacing, band |
| B | P4 furniture | book | summary records | furniture, page labels, blanks, dividers |
| C | P5 blocks | page | lines + survey + furniture | paragraphs, quotes, headings, tables |
| C | P6 structure | book | blocks | heading levels, sections, printed TOC |
| C | P7 semantics | book | sections, blocks | page kinds, section roles |
| C | P8 compose | book | everything | stitched paragraphs, notes, figures, TOC |
| C | P9 emit | book | everything | `.airbook` |

Pass A is chunked and cached per page. Pass B reads only small summaries. Pass C streams pages
again with a one page overlap.

Cost on Dorian: extraction under a second, all other stages together under a second, 182 page
images about three seconds at 110 dpi. A 400 page digital book should finish in single digit
seconds. A scanned book costs 0.4 to 1 second per page for OCR and is the only slow case.

---

## 5. Stages

Each stage below has the same shape: purpose, input, output, how, failure, acceptance.

### P0 Probe

**Purpose:** decide whether this file can be processed and which pages need OCR, before spending
time on it.

**Input:** the PDF.

**Output:** `probe.json`

```json
{
  "source_sha1": "9f2c...",
  "pages": 182,
  "page_size": [612, 792],
  "encrypted": false,
  "outline_entries": 0,
  "spread_risk": false,
  "pages_needing_ocr": []
}
```

**How**

1. Read document metadata, page count, page sizes, rotation, encryption.
2. Run a per page complexity check: does this page have usable text, a full page image, garbled
   text, or vector drawn text. One cheap pass, no OCR.
3. Read the PDF outline if present. If the extractor does not expose it, read it with a small
   library and store only `title`, `level`, `page`.
4. Flag spread risk when the modal page width is more than 1.4 times the height, or when a
   sample of pages shows two text blocks separated by a vertical gutter.

**Failure:** encrypted without a password, zero pages, or more than 95 percent of pages needing
OCR while OCR is disabled. In each case refuse with a clear error. Do not produce a half book.

**Acceptance:** on three books the profile matches what you see by opening the PDF.

### P1 Extract

**Purpose:** get text, geometry, typography and images out of the PDF once, into files we control.

**Input:** the PDF, the probe.

**Output:** `data/raw/<book>/pages/0000.json` (raw page), `pages/0000.png` (page image at 110 dpi),
and `images/` entries when a page carries real raster images.

**How**

1. One call with text metadata, blocks, images, content bounds, diagonal text skipped, and screenshots.
2. OCR only for the pages the probe flagged. Never OCR a page that has a clean text layer.
3. Write the raw page JSON exactly as returned, plus our own page index and the source page number.
4. Render page images. They are needed for figures, for the viewer, and for labelling.

**Failure:** a page that returns no items and is not blank. Record it in `page_errors`, keep going,
and surface the count in the manifest.

**Acceptance:** 182 pages, 0 errors on Dorian, and the page images match the PDF visually.

### P2 Lines

**Purpose:** rebuild lines and line level facts, because the extractor gives words and drops short
lines from blocks.

**Input:** raw page.

**Output:** `data/raw/<book>/pages/0000.json` gains `lines[]`, and `summary.jsonl` gains one record.

**How**

1. Take text items, drop empty ones, sort by y then x.
2. Group into lines when y differs by less than `max(2.0, 0.25 * font_height)`. Justified text can
   shift baseline by a fraction of a point, so the tolerance is not zero.
3. Within a line, sort by x. Insert a space when the gap between word boxes is greater than
   `0.18 * font_height`, otherwise concatenate. This keeps hyphenated words together.
4. Compute `size` as the max `font_height`, `bold` and `italic` from the font name of the majority
   of characters, `caps` when more than 80 percent of letters are uppercase.
5. Mark `hyphen` when the line ends with a hyphen and the next line starts lowercase.
6. Record the summary record for this page: line count, word count, char weighted size histogram,
   first and last line y, all margin candidate lines with their normalized text and numeric value,
   body line count.

**Failure:** two columns grouped into one line. Visible immediately as a line whose text jumps
across the gutter.

**Acceptance on Dorian:** 6,119 lines, 4 empty pages, and the page number is the last line on 174
pages. If any of those numbers drift, something changed.

### P3 Survey

**Purpose:** learn this book's own typography so later stages need no per book configuration.

**Input:** `summary.jsonl` only. No page data.

**Output:** `survey.json`

```json
{
  "body_size": 10.8,
  "body_margin": 158.6,
  "line_spacing": 14.0,
  "body_band": [146.0, 660.0],
  "page_size": [612, 792],
  "column_count": 1,
  "label_candidates": 174
}
```

**How**

1. **Body size:** the mode of line `size`, weighted by character count, over lines with at least
   20 characters. Weighting by characters stops a page full of headings from winning.
2. **Body margin:** the mode of line x among lines whose size is within 5 percent of body size.
3. **Line spacing:** the mode of the gap between consecutive body lines.
4. **Body band:** the 5th and 95th percentile of body line top and bottom y. Percentiles, not min
   and max, so one misplaced line cannot widen the band.
5. **Column count:** if body lines cluster into two or more x ranges with a gap wider than 12 pt,
   the page is multi column. Take the mode across pages.

**Failure:** a book with two legitimate body sizes (main text plus long quotations in smaller
type) can pick the quotation size as body if quotations dominate. Guard: compute the mode over
pages, and prefer the size that appears on the most pages, not the most characters in total.

**Acceptance on Dorian:** 10.8 / 158.6 / 14.0 / band 146 to 660. All four are checkable by hand.

### P4 Furniture

**Purpose:** mark running heads, footers, page numbers, watermarks, blank pages and divider pages.
This is counting, not understanding.

**Input:** summary records.

**Output:** per page, `furniture` line ids, `label`, `label_value`, `label_style`, `empty`,
`divider`.

**How**

1. **Candidates.** A line is a furniture candidate when it lies outside the body band, or it lies
   within 6 pt of the page edge, or it is a number shaped line outside the band. Nothing inside the
   body band is a candidate at this point.
2. **Normalize.** Lowercase, collapse spaces, replace digit runs with `#`, strip punctuation.
   `82` becomes `#`. A title stays a title.
3. **Group** candidates by zone (top or bottom), x bucket (20 pt), and normalized text.
4. **Runs.** For each group, walk pages in order and find maximal runs where the line appears, with
   one page of tolerance for gaps. Mark lines in a run as furniture when the run is at least 10
   pages long and coverage is at least 0.65.
5. **Odd and even separately.** Do the whole run detection twice, once for odd and once for even
   pages, then keep whichever assignment covers more pages. Alternating headers and chapter headers
   both fall out of this without special cases.
6. **Page numbers.** Among furniture candidates, take the ones whose normalized text is all `#` or
   all roman numerals. Parse the value. Accept as a page number when the value increases by one on
   at least 3 consecutive pages. Store the raw printed string as `label` and the integer as
   `label_value`. Group pages into label runs with a style of `arabic` or `roman`. A page that does
   not fit any run gets `label: null`. This is why the printed `0` on the second title page, and
   the restart at chapter one, do not produce a bogus global offset.
7. **Empty pages.** No content lines after removing furniture, no figure or table covering more than
   5 percent of the page.
8. **Divider pages.** At most 12 words after removing furniture, at most one heading shaped line,
   no paragraph shaped block, and the page is adjacent to a section boundary. This catches `APPENDIX`
   alone, and the repeated book title, which are items 7 and 5 in idea.md.
9. **Watermarks.** An image covering at least 80 percent of the page on at least half the pages is
   an artifact, never a figure. Diagonal text was already dropped at extraction.

**Failure:** removing a real line. The safety rule is that anything within the body band needs 0.90
coverage, not 0.65, and a furniture line whose text length is greater than 60 characters is never
removed inside the body band. In doubt, keep.

**Acceptance:** zero false removals on the test books, at least 95 percent of true furniture marked,
page labels correct on at least 98 percent of pages.

### P5 Blocks

**Purpose:** rebuild paragraphs, quotes, headings, tables and figures from lines, because the
extractor under splits paragraphs and invents block kinds.

**Input:** lines for one page, survey, furniture marks.

**Output:** blocks for the page.

**How**

1. **Separate.** Furniture lines are set aside as blocks with `role: furniture`. They stay in the
   model but never enter reading flow.
2. **Paragraphs by indent.** Content lines are sorted by y. A line starts a new paragraph when its
   x is at least `body_margin + 0.5 * line_spacing`, or when the previous line is short (less than
   60 percent of the text width) and this line starts at the margin. Otherwise it continues the
   paragraph above. On Dorian this splits the page body correctly, because first lines sit 14.4 pt
   in and the spacing is 14.0.
3. **Quotes.** A run of lines indented at least `body_margin + 2 * line_spacing` is a `quote`, not a
   paragraph. Dorian's indented letter at x=194.6 is caught this way.
4. **Headings.** A line is a heading candidate when its `size` is at least `body_size * 1.12`, or it
   is bold, short, uppercase, and has a vertical gap of at least `0.6 * line_spacing` above it.
   Consecutive candidate lines with no body line between them become one heading block, which is
   how a two line title page chapter title stays together.
5. **Lists.** A line starting with a marker (`•`, `-`, `1.`, `(a)`) followed by a space, with two or
   more consecutive such lines, is a `list_item`. A single one off line is not. This rejects the
   hyphenated prose line that the extractor called a list item.
6. **Tables.** Accept a table only when it has at least 2 rows with distinct y values, at least 2
   columns, and consistent cell counts, and either ruled lines exist nearby or the cell widths
   repeat across rows. Otherwise demote it to paragraphs. This rejects both invented tables in
   Dorian, which were single rows of prose fragments.
7. **Figures.** A figure block from the extractor, or an image covering at least 5 percent of the
   page and not a full page background, becomes a `figure` block with an asset reference.
8. **Marks.** Parse `*italic*`, `**bold**`, `<sup>`, `<sub>` from block text into plain `text` plus
   a `marks` list. The raw string is kept as `text_raw` on the block for debugging.
9. **Ids.** `b<page>_<n>` in reading order. Lines are consumed in order so ids are stable.

**Failure:** a paragraph split at every line (indent rule too loose), or one giant paragraph per
page (too strict). Both are visible in the viewer in seconds.

**Acceptance on Dorian:** roughly 700 to 900 paragraph blocks across the book, headings at the 13
chapter starts and the 6 named sections, zero tables, zero list items. If tables appear, the
validator is wrong.

### P6 Structure

**Purpose:** build the heading hierarchy and the section index, and find the printed contents page
so it can be hidden and used as a check.

**Input:** all blocks.

**Output:** heading levels, sections, printed TOC entries and a check score.

**How**

1. **Heading clusters.** Signature is `(round(size, 0.5), bold, alignment)` where alignment is
   `left` when x is within 4 pt of body margin, otherwise `center`. Cluster candidates. Sort clusters
   by median size, then by bold. Map to levels 1 to 4. If the PDF outline exists, use its levels and
   keep our clustering only to fill gaps.
2. **Sections.** Every level 1 and level 2 heading opens a section. Deeper headings stay inside
   their parent as subsections. Body blocks attach to the nearest heading above. A section ends at
   the next heading of the same or higher level. Content before the first heading becomes a
   synthetic section with a null title, to be classified in P7.
3. **Printed contents.** A page is a contents page when at least 40 percent of its lines end with a
   number or dot leaders, with at least 8 such lines, on consecutive pages. Mark those pages
   `artifact`.
4. **Parse the contents** into `(title, printed page)` pairs. Do not use it as truth.
5. **Cross check.** For each parsed entry, find a detected heading with similar text. If the printed
   page maps to the detected page by a constant offset, record `toc_check: pass` in the manifest;
   otherwise record the mismatch count. This catches upstream breakage for free.

**Failure:** every bold word becomes a heading, or headings vanish because the book uses run in
headings inside paragraphs. The first is fixed by the size and gap requirement. The second is
accepted in v1 and recorded in the manifest.

**Acceptance on Dorian:** 13 chapter headings, `INTRODUCTION`, `ENDNOTES`, `APPENDIX`, `PREFACE`,
`WORKS CITED & FURTHER READINGS`, `TABLE OF CONTENTS`, and the title page splits as its own section.
The printed contents check passes with `WORKS CITED` at printed 161.

### P7 Semantics

**Purpose:** the only stage with a model. Answer two questions that geometry cannot.

**Input:** blocks and sections.

**Output:** page kinds, section roles, confidences.

**How**

1. **Page kind.** Run rules first. A page whose lines are all short and numeric is not content. A
   page with fewer than 40 words, no body lines, and a heading is a strong divider or title
   candidate. Only pages where the rules are unsure (roughly 5 percent of pages) go to the model.
   Labels: `content`, `chapter_start`, `title`, `copyright`, `dedication_epigraph`, `toc`, `index`,
   `divider`, `figure`, `other`.
2. **Section role.** Run the model on every section. Input: title, first 300 characters of body,
   relative position, length in pages and words, heading level. Labels: `main`, `front_matter`,
   `back_matter`, `reference`, `artifact`, plus `read_default`.
3. **Rules that override the model.**
   - a section with no body words is `artifact`
   - a section whose title is empty and which sits before the first heading is `front_matter`
4. **Policy.**

   | Model confidence | Decision |
   |---|---|
   | above 0.80 | take the label |
   | 0.50 to 0.80 | take the label for grouping, force `read_default = true` |
   | below 0.50 | ignore the model, decide by position |
   | section before the first main section | `front_matter`, `read_default = true` |
   | section after the last main section | `back_matter`, `read_default = false` only if confidence is above 0.80 |

**Failure:** the model hides the novel. Tested explicitly with a case called `chapter_not_hidden`.

**Acceptance:** on the seed book, every section role matches the human labels exactly. On held out
books, above 0.90 accuracy for role, above 0.97 for hide precision.

### P8 Compose

**Purpose:** turn marked blocks into the reading sequence, joining what the page boundary split,
and attaching everything that is not prose.

**Input:** blocks, sections, furniture, page images.

**Output:** final ordered blocks, assets, TOC.

**How**

1. **Stitch.** Walk blocks in reading order. Merge the last paragraph of a page with the first of the
   next page when all of these hold:
   - both are paragraphs
   - the first does not end with `. ! ? : ; " ' )` or an ellipsis
   - the second starts with a lowercase letter or a continuation word (`and, or, but, that, which,
     as, with, his, her, the, a, an, in, on, at, to, of, for, from, it, he, she, they`)
   - the section did not change
   - neither is a verse or a note

   Then dehyphenate: if the join is at a hyphen and the next character is lowercase, drop the hyphen.
   The merged block keeps `pages: [a, b]` and a `continues_into` link. Do not merge across a heading,
   a figure, a caption, a note or a verse. A missed merge leaves a visible break. A wrong merge
   destroys a sentence boundary. Be conservative.
2. **Notes.** Lines with size below 0.9 of body size in the bottom zone, starting with a number or
   symbol, become `footnote` blocks with `role: note`. They are never merged and never part of the
   reading flow by default. Endnotes are ordinary sections with role `reference`.
3. **Figures.** Crop the page image at the block bbox with 6 pt padding at 200 dpi. Attach a caption
   when the next block is short, starts with `Figure`, `Fig.`, `Plate`, `Illustration` or `Map`, and
   sits within 40 pt.
4. **Tables.** Keep the structured grid when the validator passed. Otherwise crop the region as one
   image and emit a `figure` block with `kind: table`.
5. **TOC.** Build from sections with level 1 and 2 and role not `artifact`, pointing at section ids.
6. **Order.** Final order is: sections in reading order, each with its blocks; within a section,
   blocks by page then y. The printed contents page keeps its place but is role `artifact`.

**Failure:** prose that jumps from a page bottom to the next section top (wrong merge across a
section boundary), or a paragraph that loses its first word because the join dropped a hyphen that
was real.

**Acceptance:** read 10 pages. It should read like a book. Seam errors under 1 per 100 page
boundaries.

### P9 Emit

**Purpose:** write one stable file the app can consume, plus the numbers needed to judge quality.

**Output**

```
manifest.json
  schema, source_sha1, engine, extracted_at
  models: {page_kind, section_role}
  stats: {pages, blocks, sections, furniture_lines, merges, notes, figures,
          toc_check, seconds: {per stage}}
  confidence: normal | low
book.json
  meta, pages, blocks, sections, toc, assets
assets/*.png
```

Mark the book `low` confidence when more than 25 percent of sections were decided below 0.8, or
when page label coverage is below 50 percent, or when more than 10 percent of pages failed.

**Failure:** a file the app cannot parse. Prevented by a schema version and by validating the
written JSON against the model before writing.

**Acceptance:** unzip, validate, and render a book end to end from the file alone.

---

## 6. Chunking, caching and repair

Pass A processes 20 pages at a time, writes each page to disk, and appends one summary record. Pass
B reads only the summaries. Pass C streams pages again with one page of overlap so stitching has a
neighbour.

```
data/raw/<book>/
  probe.json
  summary.jsonl
  survey.json
  furniture.json
  pages/0000.json
  pages/0000.png
  images/
```

Cache keys: source sha1, engine version, schema version. A change in any of them invalidates the
cache. A change in a model version invalidates only P7 onwards, so relabelling does not force
re-extraction.

Repair: `airbook rebuild <book> --page 87` re-extracts that page if needed, reuses the cached
survey and furniture, and rewrites only the affected page, its blocks and its section. The summary
record is recomputed for that page only. The full book is not touched.

Resume: if the process dies during pass A, completed pages are on disk and the run continues from
the first missing page.

On device later, pass A runs in chunks and pass B is small enough to fit in memory for a 1000 page
book, because a summary record is a few hundred bytes.

---

## 7. The models

Two models. Both small enough to ship inside an app, and both trainable on one laptop.

### 7.1 Section role

**Input:** section title, first 300 characters of body text, and six numbers: relative position,
pages, words, heading level, is before first main section, is after last main section.

**Features:** character 3 to 5 gram counts over title plus body prefix, about 30,000 of them, plus
the six numbers.

**Model:** logistic regression, one head for role, one for `read_default`. Artifact 1 to 3 MB.
Training seconds. Inference microseconds.

**Why it works:** it sees fragments like `ack`, `ntro`, `pref`, `edit`, `trans` and learns their
weights together with position. It generalizes to unseen titles because the fragments overlap, which
a keyword list cannot do.

**Ceiling:** the teacher, human or LLM, is better. The model's job is to reproduce most of the
teacher's decisions offline, forever, without a network.

### 7.2 Page kind

**Input:** first 60 words of the page and layout numbers: word count, short line ratio, digit ratio,
uppercase ratio, lines ending in numbers, presence of `ISBN`, `©`, `http`, image coverage, table
count, column count, position in book.

**Model:** gradient boosted trees on the numbers, with the text features from a linear model, or a
single calibrated linear model if it performs as well. Under 1 MB.

**Runs on:** only pages flagged as suspicious, roughly 5 percent.

### 7.3 Rules

No model for furniture, reading order, headings, levels, blank pages, or stitching. Those are
measurable, and a model would only add latency and a new way to be wrong.

---

## 8. Labels

Two closed label sets. No free text.

**Page:** `content`, `chapter_start`, `title`, `copyright`, `dedication_epigraph`, `toc`, `index`,
`divider`, `figure`, `other`.

**Section:** `role` one of `main`, `front_matter`, `back_matter`, `reference`, `artifact`, plus
`read_default` boolean, plus `title_ok` boolean.

Two definitions keep labelling consistent:

1. An ambiguous page is labelled by its first 20 lines.
2. `read_default` means: would a normal reader of this genre read this as part of the book.

Automation: an LLM may produce labels, but it receives exactly what the tiny model will see at
runtime, never more. Run it twice at temperature 0, keep only agreements, and send disagreements to
a human. Store `source`, model id and prompt version with every label. Five books stay human only
and are the only thing used for final measurement. Labels for sections can only be produced after
P6 works, because a section label attaches to a detected section.

---

## 9. Evaluation

| Metric | Definition | Target |
|---|---|---|
| false removal | real prose marked furniture | 0 on test books |
| furniture recall | true furniture marked | above 0.95 |
| page label accuracy | printed label correct | above 0.98 |
| heading F1 | title and level against hand check | above 0.90 |
| section role accuracy | on 5 human only books | above 0.90 |
| hide precision | hidden sections that should be hidden | above 0.97 |
| seam errors | bad or missing merges per 100 boundaries | below 1 |
| figure capture | figures correctly cropped and placed | above 0.95 |

Plus, every milestone, read 10 pages of output. No metric replaces that.

---

## 10. Appendix

### 10.1 Starting thresholds

| Rule | Value |
|---|---|
| line y tolerance | `max(2.0, 0.25 * font_height)` pt |
| word gap for a space | `0.18 * font_height` pt |
| furniture run length | 10 pages |
| furniture coverage | 0.65 of the run |
| furniture inside body band | 0.90 coverage, max 60 characters |
| page number monotonic run | 3 consecutive pages |
| body size ratio for a heading | 1.12 |
| heading gap above | 0.6 * line spacing |
| paragraph indent | 0.5 * line spacing |
| quote indent | 2 * line spacing |
| join across pages | no terminal punctuation, next starts lowercase |
| model trust | 0.80 |
| low confidence book | over 25 percent of sections |

### 10.2 File layout

```
engine/
  probe.py  extract.py  lines.py  survey.py  furniture.py
  blocks.py  structure.py  semantics.py  compose.py  emit.py
  model.py            model wrappers
  book.py             the record types and validation
models/
  section_role.pkl
  page_kind.pkl
tools/
  viewer.py           page viewer / inspection
  labeler.py          labelling UI server
  train.py            training and export
  evaluate.py         metrics against golden
data/
  raw/<book>/         cached extraction
  labels/<book>.jsonl
  golden/<book>.jsonl
out/
  <book>.airbook
```

### 10.3 CLI

```
airbook dump    <pdf>              extract and cache, no book assembly
airbook build   <pdf> -o <file>    full pipeline
airbook rebuild <book> --page 87   repair one page
airbook inspect <file>             text summary of a container
airbook eval    <golden dir>       metrics
```

### 10.4 Schema versioning

`book.json` and `manifest.json` carry `schema: 1`. Any change to a field that the app reads bumps
the number. The engine refuses to emit a schema it cannot validate.

---

## 11. Open decisions

1. Whether inline `marks` are rendered or ignored by the app. The engine keeps them either way.
2. Whether the introduction of a scholarly edition defaults to readable or optional. This is a
   product opinion, and it must be labelled into the seed book so the model learns it.
3. Whether scans are worth supporting in the first release, given that OCR quality changes the
   accuracy of everything downstream.
