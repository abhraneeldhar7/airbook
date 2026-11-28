# airbook pipeline

One PDF in, one JSON out. Everything between happens in memory, in one process, in seven steps. No
intermediate files, no caching layer, no chunking.

---

## The flow

```
pdf
 |
 1  parse       liteparse  -> pages[].lines[]
 2  furniture   mark repeated junk, page numbers, blanks
 3  blocks      lines -> paragraphs, headings, quotes, notes, figures
 4  structure   heading levels -> sections, toc
 5  compose     stitch across pages, join hyphenated words, final order
 6  labels      page kinds, section roles (rules, then optional models)
 7  write       crop figures, emit one .airbook file
```


```python
book = parse(pdf)
furniture(book)
blocks(book)
structure(book)
compose(book)
labels(book)
write(book, out)
```

That is the whole architecture. The rest of this document is what each step actually does.

---

## No document classes

There is no notion of a document kind anywhere in the engine. No classifier for it, no branch on it,
no config per kind, no rule that says "if this looks like X". Every rule branches on a number or a
short string that any document can produce: how many columns, how many heading levels, which block
kinds occur, how wide the gutter is, how good the text layer is, how often a line repeats.

If a rule needs to know the subject matter to work, the rule is wrong. The only place subject matter
appears is inside the section role model, and only as text features, never as a category.

---

## Decisions, so we stop relitigating them

1. **Pages are records in one array.** Each page carries its printed label and its PDF page number.
   Sections are a small index over blocks, derived from headings. A page is never a section, because
   a paragraph that crosses a page would split into two sections and the reader shows a seam.
2. **Output is structured JSON**, packed as `<book>.airbook` with its assets. A markdown render is a
   debug view, never the product. JSON is the only form that carries roles, page labels, confidence
   and block structure. Markdown throws all of that away.
3. **One process, memory only.** No per page files, no caches, no intermediate formats.
4. **Models are optional.** With no model file present the pipeline runs rules only, so the engine is
   usable from day one and improves as labels arrive.
5. **Never fail a book.** An unknown layout still produces readable text, marked low confidence.
   Refusing to output is worse than outputting with a warning.

---

## What the parser gives us

Measured on the test book, because these facts drive everything.

| Given | Reality | Consequence |
|---|---|---|
| text items | one per **word**, with x, y, w, h | we group them into lines |
| `font_size` | always `1.0` | ignore it |
| `font_height` | the real size: 13.92 heading, 10.80 body, 8.88 notes | this is the signal |
| `font_name` | includes `Bold`, `Italic`, `SC` | weights and emphasis come from here |
| `blocks` | drop short isolated lines, invent tables | use as hints, never as truth |
| `blocks[].text` | contains `*italic*`, `<sup>`, `<sub>` | parse into text + marks |
| page numbers | at y=674, outside the body band | never find them with percentage margins |

---

## Data in memory

Four records. A book is one object holding lists of these.

```
Book      pages[], sections[], toc[], assets[], meta{}
Page      index, width, height, lines[], blocks[], label, kind
Line      text, x, y, w, h, size, bold, italic, role
Block     id, kind, level, role, text, marks[], bbox, pages[], section
Section   id, title, level, blocks[], role, read_default, confidence
```

`role` on a line is `content`, `furniture`, `header`, `footer`, `number`, `note`, `empty`.
`kind` on a block is `paragraph`, `heading`, `quote`, `code`, `formula`, `list_item`, `note`,
`caption`, `figure`, `table`, `rule`.
`role` on a block is `content`, `furniture`, `note`, `artifact`.
`role` on a section is `main`, `front_matter`, `back_matter`, `reference`, `artifact`.

Two things are deliberately separate:

- **kind** is what it looks like. A footer is a paragraph by kind.
- **role** is what it is for. That footer is furniture by role.

The page is the unit of storage and provenance. The section is the unit of navigation. A page knows
its printed label; a section knows its page; both point at blocks by id.

---

## 1. Parse

**In:** PDF bytes. **Out:** `Book.pages[]` with lines.

1. Run liteparse once with blocks, text metadata, and images enabled. No OCR for digital books.
2. For each page, group text items into lines:
   - sort by y then x
   - same line when y differs by less than `max(2, 0.25 * height)`
   - join words in x order, insert a space when the gap is more than `0.18 * height`
   - `size` is the **max** height on the line, not the median. A heading drawn as "C" at 13.9 plus
     "HAPTER" at 10.8 plus "VIII" at 13.9 is still a 13.9 line
   - `bold` and `italic` from the font name of the majority of characters
3. **Column order.** Single column pages read top to bottom. If a page has two dense x clusters
   separated by a gutter wider than `2 * spacing`, it is multi column: cut the page into vertical
   bands at any line that spans the gutter (a full width heading or figure), then read each band
   column by column. Multi-column pages, including contents pages and indexes, need this. Nearly
   everything else does not, so the check only runs when the clusters are obvious.
4. Keep the parser's blocks and images on the page as hints. Do not copy their kinds.
5. Record page numbers as `source_page` (1 based, for pointing at the PDF). Our `index` is 0 based.

**Check:** 182 pages, 6,119 lines, 4 empty pages on the test book.

No page images are made here. Images are only produced later, and only for the few pages that have
a figure, because a figure needs a crop.

---

## 2. Furniture

**In:** all pages. **Out:** every line marked, every page labelled.

This runs over all pages because repetition is a property of the book, not of a page. This is also
why one book object beats per page files: the whole evidence is already in hand.

1. **Book typography.** Char-weighted mode of line `size` is body size (10.8). Mode of line x among
   body lines is body margin (158.6). Mode of the gap between body lines is line spacing (14.0).
   Body band is the 5th and 95th percentile of body line y (146 to 660).
2. **Candidates.** Lines outside the band, or within 6 pt of the page edge.
3. **Normalize.** Lowercase, collapse spaces, digits to `#`, strip punctuation.
4. **Runs.** Group candidates by zone, x bucket, and normalized text. For each group find runs of
   consecutive pages where it appears, allowing one gap. It is furniture when the run is at least 10
   pages and it covers at least 65 percent of them. Repeat for odd and even pages separately, then
   keep the better assignment. This is what catches headers that change at every section.
5. **Page numbers.** Candidates that are all digits or all roman numerals, whose value increases by
   one on three consecutive pages, are numbers. Store the printed string as `page.label` and the
   integer as `page.label_value`. Group them into label runs. A page that fits no run gets null.
   That is how a printed `0` on a title page and a restart at the first section both stay correct.
6. **Empty and divider.** Empty: no content lines left. Divider: at most 12 words, at most one
   heading shaped line, no paragraph, next to a section boundary. That is `APPENDIX` alone and the
   book title repeated.

**Check:** zero real prose marked as furniture. Page labels correct. If a line inside the body band
would be removed, require 90 percent coverage and a short line, otherwise keep it.

---

## 3. Blocks

**In:** lines. **Out:** blocks.

The parser under splits paragraphs and invents kinds, so we build them again from lines.

1. **Paragraphs.** Walk content lines top to bottom. A line starts a paragraph when its x is at
   least `margin + 0.5 * spacing` (the reference file has first lines at 173, margin 158.6, spacing 14), or
   when the previous line was short and this one starts at the margin. Otherwise it continues.
2. **Quotes.** Lines indented at least `margin + 2 * spacing` (x=194.6 in the reference file) are a `quote`.
3. **Headings.** `size >= body * 1.12`, or bold, short, uppercase, with a gap of at least
   `0.6 * spacing` above. Adjacent heading lines with no body between them form one heading.
4. **Notes.** Size below `0.9 * body`, in the bottom zone, starting with a digit or symbol.
5. **Code.** A run of lines whose majority font is monospace (`Mono`, `Courier`, `Consolas`, `Code`,
   `Menlo`), or whose character mix and indentation look like source, is a `code` block. Code is
   never stitched, never dehyphenated, and every line break is kept. It is the one block kind where
   the layout is the content.
6. **Formulas.** A run containing math fonts (`CMMI`, `CMSY`, `MSAM`, `Symbol`) or a dense mix of
   operators and Greek characters becomes a `formula` block. Keep the extracted text, render it in a
   monospace or scrollable box, and never try to rebuild the math.
7. **Tables.** Accept the parser's table only if it has 2+ rows at different y, 2+ columns, and
   consistent cell counts. Otherwise demote it to paragraphs. This kills invented tables.
8. **Lists.** 2+ consecutive lines starting with a marker. A single one off marker is prose.
9. **Marks.** Turn `*italic*`, `**bold**`, `<sup>`, `<sub>` into plain text plus `marks[]` ranges.
10. **Figures.** A figure block, or an image covering 5 percent of the page and not a full page
    background. Crop happens in step 7.

**Check:** about 700 to 900 paragraphs, zero tables, zero lists on the test book.

---

## 4. Structure

**In:** blocks. **Out:** levels, sections, toc.

1. **Levels.** Two signals. Style cluster: `(size rounded to 0.5, bold, alignment)`, sorted by size,
   into levels 1 to 4. Numbering: a title starting `7` is level 1, `7.2` level 2, `7.2.3` level 3.
   Documents with numbered headings often change style only slightly between levels, so numbering is
   the stronger signal there. Use numbering when the title has it, otherwise the style cluster. If
   the PDF has bookmarks, use those instead.
2. **Sections.** Every heading opens a section, nested by level. Body blocks attach to the nearest
   heading above. Text before the first heading becomes a synthetic section with a null title.
3. **Printed contents.** A page whose lines mostly end in a number or dot leaders, at least 8 of
   them, is a contents page. Mark it `artifact` so the reader hides it.
4. **Cross check.** Parse the printed contents into title and page pairs, and verify our detected
   headings map to those pages by a constant offset. The reference file contents say `Works Cited 161`, and
   our detected heading is on printed 161. Record pass or the mismatch count in the output meta.
   This is a free unit test on every book, and nothing in the pipeline depends on it.
5. **Toc.** From sections at levels 1 to 3, pointing at section ids.

**Check:** every top level heading in the reference file is found, including the untitled sections
before and after the body.

---

## 5. Compose

**In:** sections whose blocks are already classified by kind. **Out:** the final reading sequence.

One job: undo the damage the page boundary did. A page is a printing artifact, not a paragraph
boundary. This stage is mechanical repair, no judgement.

1. **Stitch.** Merge the last paragraph of a page with the first paragraph of the next page when all
   hold:
   - both are `paragraph`
   - the first does not end in `. ! ? : ;` or a closing quote
   - the second starts lowercase or with a continuation word
   - the section did not change
2. **Dehyphenate.** If the join falls on a hyphen and the next character is lowercase, join the word
   and drop the hyphen. `homo-` plus `sexuality` becomes `homosexuality`.
3. **Never merge** across a heading, a figure, a table, a note, or a block whose line breaks are
   content (code, verse). Those are already separate blocks with separate kinds, so this is a guard
   against the wrong kind being assigned upstream, not a special case here.
4. **Final order.** Sections in order, blocks by page then y. The merged block keeps
   `pages: [a, b]` so the reader can show "pages 99 to 100". Notes stay on their page and stay out of
   the flow by role.

**Check:** seam errors below 1 per 100 page boundaries, and a read of 10 pages around boundaries that
looks continuous.

---

## 6. Labels

**In:** composed blocks and sections. **Out:** page kinds, section roles, confidences.

The only step that judges instead of measures. Two narrow models live here, and both are optional:
with no model file present this step falls back to position rules and the pipeline still runs.

### 6.1 Page kind model

Runs only on pages that are not normal body flow, about 5 percent of them. Labels: `content`,
`section_start`, `title`, `copyright`, `dedication_epigraph`, `toc`, `index`, `divider`, `figure`,
`other`.

Rules settle the obvious cases first: a page of nothing but short numeric lines, a page with no body
words, a page holding a single heading. The model sees the first 60 words plus layout counts (short
line ratio, digit ratio, uppercase ratio, image coverage, position) and answers the rest. Gradient
boosted trees, under 1 MB, under a millisecond.

### 6.2 Section role model

Runs on every section. Input is the title, the first 300 characters of body text, and five numbers:
relative position, pages, words, heading level, and whether it sits before or after the main block.
Character 3 to 5 gram counts plus logistic regression, about 1 MB, trains in seconds, roughly 90
percent on unseen documents with about 1500 labelled sections.

Output is `main`, `front_matter`, `back_matter`, `reference`, `artifact`, plus a probability for
`read_default`.

### 6.3 Policy

- above 0.8 confidence, take the label
- between 0.5 and 0.8, take it for grouping but force `read_default = true`
- below 0.5, ignore the model and decide by position
- anything before the first main section is front matter and readable

The safe default matters more than accuracy: a hidden page of body text is a broken book, an extra
preface is not.

### 6.4 Why only two

Furniture, headings, levels, blanks and stitching are countable, so they get rules. A model there
would add latency and a new way to be wrong without adding accuracy. The two models exist because
"is this page a title page" and "would a reader skip this section" are questions about meaning, and
no measurement answers meaning.

If rules later plateau on block kinds for damaged layouts, a third model over numeric block features
is the next candidate. Not now.

### 6.5 Lifecycle

```
labels (human or LLM)  ->  train.py  ->  models/*.pkl  ->  engine loads at startup
```

`train.py` reads the label files plus the features the engine exports, fits both models, evaluates
only on documents that were never trained on, and writes each model with a version string. The engine
loads them if present and records the versions in the manifest. The LLM is never called at runtime;
it only produces labels offline.

---

## 7. Write

**In:** the book. **Out:** `<name>.airbook`.

1. **Crop figures.** For each figure block, render its page at 200 dpi and crop the block box with
   6 pt padding. Attach a caption when the next block starts with `Figure`, `Fig.`, `Plate`,
   `Illustration` or `Map`. Tables that failed validation are already paragraphs, and tables that
   passed keep their cell grid.
2. **Pack.** A zip with `book.json` and `assets/`. The JSON is the real output: pages with their
   labels and block ids, blocks with text and marks, sections, toc, and a `meta` block with counts,
   model versions, and the contents cross-check result.
3. **Debug render.** `--markdown` also writes a plain markdown render of the same data. It exists so
   a human can read the output during development. It is a debug view, not a product format, and it
   loses roles, labels and confidence.

Nothing in the file refers to fonts.

---

## Labelling and evaluation

This is offline work, not a pipeline step. It produces the labels step 6 trains on and the numbers
that say whether the engine works.

Page labels: `content`, `section_start`, `title`, `copyright`, `dedication_epigraph`, `toc`,
`index`, `divider`, `figure`, `other`.

Section labels: `role` one of `main`, `front_matter`, `back_matter`, `reference`, `artifact`, plus
`read_default`.

If an LLM produces labels, it gets exactly the input the tiny model gets, nothing more. Two runs at
temperature 0, keep agreements, review disagreements by hand. Five documents stay human only and are
the only thing used for final numbers.

Metrics that matter, in order:

1. real prose marked as furniture: must be 0
2. hidden sections that should have been hidden: above 0.97
3. section role accuracy on held out documents: above 0.90
4. heading F1: above 0.90
5. seam errors per 100 page boundaries: below 1

Plus: read 10 pages of the output. If it does not read like a book, nothing else counts.

---

## What is deliberately not here

| Not doing | Why |
|---|---|
| a file per page | the page is an object in a list, not a file. All book level decisions need the whole array |
| pre-rendered page images | only figures need a crop, and only when there is a figure |
| chunked processing and resume | a 400 page book parses in a second. If it fails, fix it and rerun |
| cache keys and repair commands | there is nothing to repair, rerun is the repair |
| separate module per step with file handoffs | steps are functions on one object |
| OCR in v1 | different input quality, later |
| a layout model | parser geometry plus the rules above handle digital books |
| a generative model on device | slower, larger, non-deterministic, and this is a counting job |
| a rule per document class | there are no document classes. Rules branch on measurements: columns, sizes, gaps, repetition |
| a "supported formats" list | anything that gives text and geometry goes through the same seven steps |

---

## Coverage

The engine never asks what kind of document it is, so the test set is not described by subject
matter either. Every document is placed by the measurements the pipeline actually branches on. A
document earns its place by taking a value the engine has not been tested against, and when two
documents share the same values, keep the one with the worse layout. The goal is failure, not
variety.

| Property | Values it must survive | Documents |
|---|---|---|
| text layer | clean / partial / absent / decodes to garbage | 8 |
| columns | 1 / 2 / 3 | 6 |
| heading depth | none / 1 level / 2 to 3 levels / numbered to 3 or more | 7 |
| block content | prose only / tables / images / code / formulas / line groups where breaks are content | 8 |
| running furniture | none / alternating / changes at every section / numbers only | 5 |
| front and back matter | none / light / heavy | 5 |
| length | under 200 / 200 to 600 / over 800 pages | 5 |
| page geometry | upright / rotated / two pages per sheet | 4 |
| text encoding | clean / damaged characters / ligatures / missing spaces | 3 |

Values overlap, so about 36 documents cover the grid. That is enough to stop guessing and small
enough to label.

Keep the files in `prototype/test_pdf/`. PDFs are gitignored, so the corpus never enters history.
Prefer documents with real typesetting over ones generated from plain text, because generated files
have no typographic structure to find.

---

## Build order

1. **Coverage and labels.** Add one document per missing value above. Hand label five of them
   completely: every section role, and page kinds on the front and back pages. This is the ruler
   everything else is measured against, and it takes an afternoon. claude.md is right that the
   labels are the real bottleneck, so they start first, not last.
2. **parse** and the viewer. Look at real pages across the values before writing any rule.
3. **furniture**. Measure false removals and page labels across the set, not on one file.
4. **blocks** and **structure**. Read section lists from three files that differ in columns,
   heading depth and block content.
5. **compose** and **write**. Read ten pages of each.
6. **labels and models**. LLM labels for the rest, train, then measure only on the five held out.
7. **scans**, then the remaining values.

Steps 2 to 5 are the engine and need no labels, no training and no AI.

---

## Files

Code organization only. One process, one book object.

```
prototype/
  airbook/
    book.py         the four records, build(), write()
    parse.py        step 1
    furniture.py    step 2
    blocks.py       step 3
    structure.py    step 4
    labels.py       step 6
    compose.py      step 5
  models/           section_role.pkl, page_kind.pkl
  viewer.py         dev tool, page viewer
  labeler.py        dev tool, labelling
  train.py          dev tool, training
  eval.py           dev tool, metrics
  out/
  data/
  test_pdf/
```



