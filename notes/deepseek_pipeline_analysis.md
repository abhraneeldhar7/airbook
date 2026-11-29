I ran the actual tools before writing this: liteparse with text_items, blocks, images, complexity, content_bounds, screenshots and OCR, plus pymupdf/pypdf for metadata, outlines and page labels. I also built the current pipeline on all 7 PDFs and inspected the JSON/Markdown. Here is what is actually happening.
Short version
The parser is not the main problem. The decision layer is. The current pipeline throws away most of the evidence the parser already gives it, then tries to re-derive it with per-line rules. That is why it feels like a noob pipeline: it works on clean novels like Dorian Gray and collapses on real books.
The biggest missing pieces are:
1. It does not decide per page whether the page is native text, a scan, a mixed page, or a cover.
2. It disables OCR by default, so covers and scanned pages become blank.
3. It has no image policy, so page scans become "figures" and covers disappear.
4. Furniture detection only matches repeated text, so changing running heads survive.
5. Headings are detected by font size/bold alone, so TOC pages and bold paragraphs become hundreds of sections.
6. It ignores PDF metadata, PDF outline, page labels, table cells, and the parser's image data.
7. It treats each page as a section, which is why one bad heading creates one section per page.
What the PDFs show
PDF	What is actually there	What the current build does
Dune	p1 cover is a full-page raster with no extracted image. p5 title page is an embedded 642x951 image. p3 TOC. p8 "Book One DUNE" is a part divider. p9 has an italic epigraph plus attribution plus body. No printed page numbers. Metadata + 10 outline entries.	Cover lost, title image lost, 60 sections, 0 assets. The p9 epigraph is parsed correctly into JSON but then hidden from the Markdown because its section is marked non-readable.
UX101	p1 cover image 335x512. p2 title+author. 3 TOC pages. 33 figures. Centered footer page numbers. No outline.	Cover lost, p2 labelled copyright, 267 sections, 123 pages marked section_start, 219 TOC entries.
Dorian Gray	Title p1, copyright p2, TOC p3, centered roman/arabic numbers, no images, no outline.	Best case: 25 sections, 105 merges, labels i..164. But the title page is skipped and 0 assets.
Joy of UX	p1 cover is a full-page raster. p2 title only, p3 title+author (duplicate). p4 two-column copyright/credits. TOC p7-11. Running heads at top y≈34, page numbers alternating left/right, section name changes every page. p17 has a 32-tile background image with text on top. Figures with captions. Outline 73. Exact page labels present.	Cover lost, TOC treated as headings, 111 sections, only 6 merges, running heads kept, alternating margins break indentation, hyphenation becomes "enthusi asm".
Krug	p1 cover is a scan. p2 title. p6 TOC. p13 table with real cell text. Promotional image repeated at the bottom of many pages. Pages are page-images with a text layer. Outline 135.	Cover lost, 206 sections, 151 "assets" which are mostly full-page images duplicated next to their own text, table cells discarded, promo image not filtered.
C++ For Dummies	p1 cover is a full-page image. p2 and p4 are duplicate title pages. TOC p8-17. p24 is a "Part I" divider with art. Changing running heads + page numbers at top. Outline 330.	Hard crash: PDF error: page not found. With continue_on_page_error=True it parses fine with 3 bad pages.
Project Hail Mary	p1 vector-art cover with garbage text layer. p2 image cover. TOC p4-5. Diagrams p6-7. p8 has a "CHAPTER 1" image strip plus story text. Outline 37 (Chapter 1 is page 8).	42 pages marked section_start, only 1 asset, covers and diagrams lost, the "CHAPTER 1" image text missed.
The current pipeline is genuinely good on Dorian Gray. That tells me the line/paragraph core is not worthless. The failures are concentrated in ingest coverage, furniture, structure, images and identity.
Where the pipeline is actually lacking
1. It ignores most of what the parser gives it
parse.py keeps only text_items plus table/figure hints. It discards:
- blocks with kind, level, bold, italic, rows, text_item_indices
- images with bbox, bytes, duplicate_of
- complexity with needs_ocr, full_page_image, image_coverage, reasons
- content_bounds
- page_label
- doc_meta
- screenshot()
- OCR output
That is not a small loss. It is the difference between "I have a page image and an OCR layer" and "I have nothing".
2. OCR is off by default, and OCR gating is wrong
With ocr_enabled=False, C++ page 1 and Krug page 1 have zero text. They become blank pages and the cover is lost.
With OCR on, those pages produce text, but it is marked by font_height == 0. That is a useful signal: native text has font metrics, OCR text does not. The pipeline currently does not distinguish them.
Also, liteparse will not OCR an image region if the page already has a text layer. Mary page 8 is exactly that case: the story text is native, the "CHAPTER 1" strip is an image, and the strip is never read. I tested cropping that strip and OCR-ing it separately. It works, though the OCR quality on the outlined lettering was poor ("CHARPT ER 9" instead of "CHAPTER 1"). Region OCR is viable, but it needs a quality gate and probably a better OCR model.
3. There is no page source decision
Every page is forced through the same native-text path. A real pipeline needs a page-level decision:
- native: good text layer, use it.
- scan: no native text, render page, OCR it.
- mixed: native text plus large images, use native text and treat images as figures or region-OCR them.
- cover: full-page raster, preserve as cover, do not try to read it as body text.
- blank/divider: after furniture removal, decide.
This one change fixes covers, scans, and most of the "why is this page empty" problem.
4. Furniture is text-repetition-only
furniture.py groups margin lines by normalized text and requires the same text on 10+ pages with 65% coverage. That works for "chapter 8" but fails for "CURRENT STATE OF THE ART" and "STEP 1: WHO?", which change every page.
Your question was whether liteparse structure hints plus repetition is the best signal. The answer is no:
- The structure tree is absent in all 7 PDFs.
- liteparse block hints are unreliable (it labels bold paragraphs as headings, and misses real headings).
- Repetition alone cannot catch a running head whose text changes.
The best signal is a margin slot model:
- A running head is not a string. It is a slot: a stable position, stable typography, stable height, occupied on most pages.
- Learn slots from the document itself. On Joy of UX, the top band has two slots: page number at x≈36 and running head at x≈84 on even pages, mirrored on odd pages. The running head text changes, but the slot is occupied on almost every page.
- Classify a slot as furniture when it has high page coverage, stable position, stable style, and is isolated from the body by a gap.
- Detect page numbers separately as a monotonic numeric/roman sequence, including alternating sides.
- Detect repeated images (Krug's bottom promo) as image slots using the same idea.
This is generic, learned per document, and has no word lists.
There is also a chicken-and-egg bug today: band is computed from body lines before furniture is removed. On Joy of UX the band becomes [33.9, 615.9], so the running head at y=34 is inside the body band and can never be marked as furniture. The band must be character-weighted and robust to a few short margin lines.
5. Headings are detected by size/bold only
On Joy of UX page 17, the body text is 12pt bold against a 9pt body, so every line becomes a heading. On TOC pages, every entry becomes a heading. That is why 66 pages produce 111 sections and 164 pages produce 267 sections.
A heading needs more than "bigger or bold":
- short (1-2 lines, under ~80 chars)
- isolated by whitespace above and below
- style distinct from the surrounding body
- not a full-width multi-line run
- optionally numbered, or matched against the PDF outline or printed TOC
A run of 3+ consecutive "heading-like" lines is almost always a TOC or a display block, not 3 headings.
6. Sections are built from pages, not headings
This is the deepest structural mistake. Because every heading opens a section and headings are over-detected, you get one section per page. Then the reader filters sections by read_default, and real content disappears. The Dune epigraph is in the JSON but missing from the Markdown because its section was marked non-readable.
Pages should be anchors, not sections. Sections should start at real headings. The app can still show "Page N" separators and printed page numbers.
7. Reading order is a fragile two-column heuristic
The current _columns() test is clever, but it only handles two clean columns. It fails on:
- the two-column copyright page in Joy of UX (text interleaves: "Publisher claimed as trademarks... Mark L. Taub")
- sidebars and captions
- pages with a wide header plus columns below
The standard fix is recursive XY-cut on line boxes: find the largest vertical gutter, split, recurse; then find horizontal bands. That handles 2+ columns, sidebars and mixed layouts without per-book rules.
8. There is no image policy
Images are only used when the parser happens to emit a figure block. There is no distinction between:
- cover
- page scan
- figure
- table image
- background/tile pattern
- decorative logo/rule
- repeated promotional image
That is why Krug produces 151 assets (mostly full-page images duplicated next to their own text) and Joy of UX loses its cover. It is also why the 32-tile background on Joy of UX page 17 is dangerous: crop it and you get 32 useless images, or one giant image with text baked in.
A page image is not automatically a figure. The pipeline needs to look at coverage, text overlap, repetition, tiling, and position.
9. Tables lose their content
Krug page 13 has real cell rows from liteparse: ['iPhone', 'Last paper', 'Last email', 'Last holdout'], etc. The current pipeline writes [table] and discards the cells. Tables need to be serialized, with the image crop as a fallback.
10. There is no document identity
Nothing reads the PDF metadata or outline. On these files, metadata alone gives you title and author for 6 of 7 PDFs. The outline gives you 330 entries for C++, 135 for Krug, 73 for Joy of UX, 37 for Mary, and 10 for Dune. That is free TOC and free heading validation.
Dorian Gray is the exception: its metadata title is 0_title and its author is the editor. So metadata is a strong prior, not gospel. Fall back to cover OCR and the first text pages.
11. Text cleanup is incomplete
Two concrete bugs:
- Dehyphenation removes the hyphen but then joins with a space: enthusi- + asm becomes enthusi asm, not enthusiasm.
- Alternating margins (Joy of UX body starts at x=84 on even pages and x=60 on odd) are treated as indentation, so body lines become quotes and paragraphs break in the wrong places.
Ligatures, soft hyphens,  , and OCR confusions also need a conservative cleanup pass.
12. One bad page kills the book
C++ For Dummies raises PDF error: page not found and the whole build dies. continue_on_page_error=True plus ocr_failure_fatal=False fixes it: the book parses with 3 page errors. That should be the default, with a per-page fallback.
The pipeline I would build
None of this is per-book. Each stage is a general signal that happens to fire on these PDFs.
Stage 0: ingest and document facts
- liteparse as the page engine, with continue_on_page_error=True, ocr_failure_fatal=False.
- A permissive document-facts reader for metadata, outline and page labels. pypdf is BSD and enough; pypdfium2 can render if needed. Keep PyMuPDF only as a dev cross-check, because it is AGPL.
- Record: page count, page sizes, rotation, encryption, metadata, outline, page labels, and per-page parse errors.
- If a page fails, fall back to another extractor or render+OCR. Never abort the book.
Stage 1: page source decision
For each page, collect:
- native text quality (alphabetic ratio, dictionary-word ratio, sane-line ratio, symbol ratio)
- OCR text quality, when OCR ran
- image coverage, full-page flag, vector coverage
- text/image overlap
- whether the page is in the first 2 pages
Then choose the source:
- cover: first 1-2 pages, full-page raster or high image coverage, low text quality. Preserve the rendered page as a cover asset. Do not treat its text as body.
- scan: low native text quality and high image coverage. Render the page, OCR it, use OCR text with boxes. Keep the page image as a page asset.
- mixed: good native text plus large images. Use native text; treat bounded images as figures; region-OCR only large text-bearing images.
- native: good native text. Use it.
- blank/divider: decide after furniture removal.
This also solves the "text layer exists but is garbage" case (Mary p1, C++ p1): compare native and OCR quality, pick the better, or fall back to the page image.
Stage 2: furniture as a slot model
1. Estimate the body band from a character-weighted y histogram, not per-page percentiles. Headers and footers have few characters, so they fall outside naturally.
2. Collect margin candidates: lines outside the body band, or isolated at the very top/bottom, separated from the body by at least 1.5 line spacings.
3. Cluster candidates by zone, side, normalized x, size relative to body, bold/italic/caps, and length. Text is only a secondary feature.
4. Classify clusters:
- page_number: numeric/roman, monotonic sequence, step ~1, alternating sides allowed. Store printed_label and printed_value.
- running_head: page coverage ≥ 0.5, stable position and style, short, isolated. Text may change.
- watermark: high coverage, stable position, large/rotated/light.
- repeated_note: identical text or image at the same position on many pages.
5. Keep removed items in page.chrome so they are available if the user enables them.
6. Use PDF page labels when present; they are exact.
This handles Dune (none), UX101/Dorian (numbers), Joy of UX/C++ (alternating numbers + changing heads), Krug (repeated promo image), and Mary (none) without book-specific rules.
Stage 3: reading order
Use recursive XY-cut on line boxes:
- split on the largest vertical gutter with substantial content on both sides and vertical overlap
- recurse
- split horizontal bands
- order top-to-bottom, left-to-right
- treat table regions as atomic
This is more robust than the current x-cluster test and handles 2+ columns, sidebars, and wide headers.
Stage 4: blocks and headings
Build paragraph runs first, then classify:
- group lines by vertical spacing, alignment, and style
- a new run starts at a gap > ~1.5 line spacings or an indent change
- heading if short, isolated, style-distinct, and not a full-width multi-line run
- paragraph otherwise
- quote only if indented on both sides or italic with an attribution nearby, not just a left indent
- list_item if a marker
- caption if near a figure and matches a caption pattern
- code/formula if the font says so
Then validate against evidence:
- match heading text to PDF outline titles, boost confidence, assign level
- match to printed TOC entries
- if 3+ consecutive heading-like runs, treat them as a TOC/display block, not headings
- merge paragraphs across page breaks and dehyphenate correctly
This fixes the Joy of UX "every line is a heading" failure and the TOC-as-headings failure.
Stage 5: sections
- A section starts at a level-1/2 heading, not at a page.
- Pages are anchors. Every block keeps page.
- Front matter before the first main heading is one section.
- Divider pages ("Book One DUNE", "Part I", "Guiding Principles") become part headings, not content and not front matter.
- This is what stops 66 pages from becoming 111 sections.
Stage 6: identity and title pages
This is the part you specifically asked for.
Sources, in priority order:
1. PDF metadata title/author.
2. PDF outline "Title Page" / "Cover" entries.
3. Cover OCR.
4. First few text pages.
5. Filename.
Then:
- Normalize title/author: case, punctuation, edition/subtitle, by, author of.
- Score pages for title-page-ness: short, centered, large font, high token overlap with title/author, near the start.
- Mark high-scoring pages as title and exclude them from the reading flow.
- Keep one canonical title-page record: text plus optional asset.
- Deduplicate pages that repeat the same title/author token set.
- Store book.title, book.author, book.aliases, book.cover_asset.
- Running heads that match the title/author become furniture.
Important: only skip a page when the remaining content is mostly identity tokens. A content page that mentions the author should not be skipped.
This handles:
- UX101 p2 and Joy of UX p2/p3 (duplicate title pages)
- C++ p2/p4 (duplicate)
- Dune p5 (image title page)
- Dorian Gray's bad metadata (fallback to the title page text)
Stage 7: images and tables
For every image rect, compute: hash, coverage, text overlap, repeat count, same-rect count, tile pattern.
Classify:
- cover: first 1-2 pages, coverage high. Render and store.
- page_scan: no/low native text, coverage high. Render, OCR, store as page asset.
- figure: bounded, coverage 1-90%, low text overlap, not repeated. Crop and store, attach caption.
- table image: overlaps a table region. Prefer structured cells; keep crop as fallback.
- background: tiled, or coverage high with text on top, or repeated across pages. Ignore for reading.
- decorative/promotional: tiny, margin, or repeated at the same position. Ignore for reading.
Crop source: prefer the embedded image bytes when clean and large enough; otherwise render the page at 200-300 dpi and crop. This avoids baking text overlays into figures.
For tables, serialize liteparse's rows/cells into the block. Render as a scrollable table in Flutter, with the crop as fallback.
This fixes:
- Krug's 151 full-page "assets" (they become page scans/background, not figures)
- Joy of UX page 17 tiles (background, ignored; text kept)
- Mary p6/p7 diagrams (figures)
- Mary p8 chapter strip (figure + region OCR, or outline)
- Dune p5 title image (title asset)
- UX101 figures (kept)
Stage 8: text cleanup
Conservative, local, no LLM by default:
- dehyphenate correctly: enthusi- + asm -> enthusiasm, not enthusi asm
- join mid-word breaks without a hyphen when the concatenation is a dictionary word
- normalize ligatures (ﬁ, ﬂ, ﬀ) with NFKC, but not inside code/math
- strip soft hyphens and zero-width characters
- repair obvious OCR confusions only when confidence is low and the fix is unambiguous
- normalize - to a dash only at render time, not in the stored text, so code and math are not mangled
The "rogue -" in Krug is mostly a source style (the book uses hyphens as dashes) plus line-break hyphenation. Local rules can handle most of it. Reserve an LLM for flagged blocks (high symbol ratio, low OCR confidence) or as an offline teacher. Do not run it per block.
Stage 9: TOC and semantics, later
- Printed TOC detection: many lines ending in numbers or dot leaders, high title-number pair ratio, usually consecutive pages. Ignore these pages for reading, but use them to validate heading levels and page mapping.
- Dynamic TOC: prefer the PDF outline, validate against detected headings, fall back to headings.
- Main/not-main classifier: defer. Record section features and default to main. Train a tiny TF-IDF + logistic regression or a small embedding + linear head on 20-30 labeled books later. Use an LLM only as the offline teacher and as a fallback for low-confidence sections.
I am deliberately not proposing a main/not-main classifier now. The only filtering I would do now is structural: cover, title page, TOC, blank, divider, furniture. Everything else stays visible, which matches your "showing as regular content means no harm" position.
What to keep from the current code
- The Book/Page/Line/Block record idea is fine.
- The line assembly from words is mostly fine, but needs letter-spacing handling and font_height/font_weight fallbacks.
- The paragraph merge across pages is a good start, but it needs correct dehyphenation and fewer punctuation restrictions.
- The debug Markdown viewer is useful. Extend it to show page image, furniture, blocks, assets and confidence.
The current furniture.py, structure.py, and labels.py should be replaced, not patched. They encode the wrong assumptions (text repetition, page-as-section, font-size headings).
Build order
 1. Robust ingest + document facts: continue_on_page_error, OCR on for scans, per-page fallback, metadata/outline/page labels. This alone fixes the C++ crash, covers, scans, and identity.
 2. Page source decision + cover preservation: native/scan/mixed/cover.
 3. Furniture slot model + page numbers: fixes running heads, footers, blank/divider.
 4. Reading order + paragraph runs + heading classification: fixes TOC pollution and section explosion.
 5. Sections from headings, pages as anchors: fixes hidden content.
 6. Image policy + tables: fixes assets.
 7. Identity + title-page skip + dedupe: fixes the book name/author requirement.
 8. Text cleanup: dehyphenation, ligatures, OCR repair.
 9. Printed TOC detection + dynamic TOC.
10. Main/not-main classifier, when you are ready.
I would also build a diagnostic HTML per PDF at step 1: page image beside detected blocks, furniture, assets, and page kind. Tuning this without a visual diff is painful.
Decisions I need from you
These change the architecture, so I do not want to guess.
1. Where does the engine run? Desktop import (Python) then Flutter reads the JSON, or on-device? If on-device, the Python stack is out and we need a different plan.
2. Licensing. Is PyMuPDF (AGPL) acceptable for the prototype, or must everything be permissive? My recommendation is liteparse + pypdf + pypdfium2, with PyMuPDF only as a dev cross-check.
3. OCR default. Auto for scan/low-quality pages only (my recommendation), always, or opt-in? Auto is slower but fixes covers and scans.
4. Page vs section model. Are you okay with pages as anchors and sections from headings? This is the change that stops one section per page.
5. Cover/title policy. Always preserve the first page as a cover asset? Keep the title page as a visual asset, or just store title/author text? My recommendation: preserve cover, keep one title-page record (text + optional asset), drop duplicates.
6. Image crop source. Prefer embedded image bytes when clean, else page render? My recommendation: yes, because page renders bake in text overlays.
7. Evaluation set. Can you label 20-30 PDFs, or should we start with the 7 and a small golden set? Even 100 labeled pages is enough to measure furniture and heading accuracy.
8. Text cleanup. Local rules only, or allow an optional LLM pass for flagged blocks? My recommendation: local rules by default, LLM only as an opt-in cleanup or offline teacher.
If you agree with the defaults, the first milestone I would implement is steps 1-3 plus identity: robust ingest, page source decision, cover preservation, title/author extraction, and furniture. That is the smallest change that makes all 7 PDFs stop looking broken, and it gives us a clean base for the rest.
I have not written any code or plan files. Tell me which defaults you want to change, and I will turn this into the concrete implementation plan.