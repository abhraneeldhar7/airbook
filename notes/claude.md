## Short answer

Use a hybrid. Geometry and statistics handle most of the clutter, and tiny classifiers handle the semantic decisions (is this section main content, is this page a copyright page). A cheap LLM acts as an offline teacher that labels your training data, plus a fallback for low-confidence pages. Your three options aren't really alternatives. They are three layers of one pipeline.

One correction: a tiny model won't make life easier by itself. The real bottleneck is labeled data and an evaluation set. Without about 20 to 30 diverse books labeled by hand, you can't tell whether any approach works.

## Tooling

- **LiteParse** is a reasonable base. It gives text with bounding boxes for every line, runs locally, and has a browser WASM build. It also renders Markdown with headings, tables, lists and images rebuilt from spatial layout, though quality varies with document complexity. For your use, the important options are stripping running headers and footers (on by default) and optional font metrics, plus the PDF's tagged structure tree when it exists. Don't treat its Markdown as the final output. Take its blocks, bboxes and font data and run your own classification on them.
- **ocria-nano** is only needed for scanned pages. LiteParse has a cheap per-page check that tells you whether OCR is needed, so digital PDFs skip OCR entirely. The model is 8.1M parameters and CPU-only, but it is brand new (weights released November 23, distilled from a larger model, reaching roughly two-thirds of its teacher's benchmark score, benchmark published by the vendor). Test it on your own scans before depending on it. The licence matters for "people own it forever": the weights are under a modified Open RAIL-M licence, separate from LiteParse's Apache 2.0, and are designed to run inside LiteParse, not standalone. Read the use restrictions.
- **Layout detector (optional, for scans and messy pages)**: PP-DocLayout-S is a ~4.7 MB ONNX model with 23 layout classes. The accuracy cost is real: 70.9 mAP for the S variant versus 90.4 for the large one, which takes ~760 ms per page on CPU. Its classes (as far as I know) include headers, footers, page numbers, footnotes and figures, which is useful for labeling clutter on pages with no text layer. For digital PDFs you likely don't need it.

## Pipeline

**1. Extract to a block model.** Group lines into blocks, fix reading order, and keep per block: text, bbox, page index, font size and weight (used for classification, then discarded), and image or complex-region crops. Tag everything and delete nothing. Each block gets a type (heading level, paragraph, figure, table, footnote, running header, page number) and a role (main, front matter, back matter, clutter). The reader filters by toggles. That is how "just mark as optional" works without losing anything.

**2. Clutter by cross-page statistics, not per-layout hardcoding.** Repetition detection is generic, not a hardcoded matcher.
- Take text in the top and bottom margin bands, normalize it (strip digits), and cluster by position. A line recurring across many pages is a running header or footer. Compute this separately for odd and even pages, since books often alternate book title and chapter title.
- A page number is a number-only or roman-numeral-only margin item that increments. Store it as a printed-page label next to the real page index.
- Watermarks are identical items at identical positions on nearly every page, or live in the image or annotation layer.
- A blank page is one with no blocks left after clutter removal.
- A divider page (just "APPENDIX", or the book title a second time) has only a few words left after clutter removal. Label it a section boundary marker, not content.

**3. Front-matter and metadata pages.** Use a page-level classifier. Signals are ISBN or © patterns, "published by", address and URL density, short fragmented lines, and position in the book. This is generic, not a hardcoded layout.

**4. Headings and TOC.** Body font size is the mode. Headings are short, standalone blocks that are larger or bolder or in caps, with extra whitespace around them. Cluster the distinct heading styles and rank them by size to get levels. If the PDF has an embedded outline or structure tree, use it, since it is far better than inference. Detect the printed TOC pages (many lines ending in page numbers or dot leaders), but use them as a cross-check on your detected headings and page mapping before hiding them. You get a free validation signal.

**5. Main vs. not-main.** Classify at the section level, not the page level. Inputs are the heading title, relative position in the book, and section length. This beats a hardcoded list because the model generalizes to "Foreword" or "A Note on the Text" without you listing them. Position alone does a lot: everything before the first chapter-like heading is probably front matter, and everything after the last one is probably back matter.

The costs are asymmetric. Hiding real content is much worse than showing an extra preface, so default to main when confidence is low. This is also partly subjective, since an introduction is core in some nonfiction books. Ship it as labels with confidence and a user override, not as a hard filter.

**6. Figures, tables, formulas.** These don't reflow on mobile. Crop them as images, or use a horizontally scrollable view for tables.

**7. Stitch across pages.** Your plan to treat each page as a section will show seams in the reader. Paragraphs and sentences break across pages, and words get hyphenated at line ends. Merge at the block level before rendering: if the last block of a page doesn't end in terminal punctuation and the next starts lowercase, join them and dehyphenate. Keep the page references as metadata on the merged block.

## Where the models go

- **Block role (header, footer, page number, heading, paragraph, and so on):** gradient-boosted trees on about 30 numeric features such as normalized position, font size ratio, repetition count, digit ratio and line length. This is kilobytes in size and trains on a few hundred labeled pages. A neural net is overkill here.
- **Section and page semantics:** small text features (character n-gram TF-IDF) plus logistic regression, or a quantized small sentence-embedding model with a linear head if you need generalization. Tens of KB to tens of MB.
- **Cheap LLM:** run it once offline over a diverse set of public-domain books to produce labels, then train the small models on them. Afterwards, call it only for pages where the local models are unsure, via a server or the user's own key. That covers your option 2 and 3 without per-page cost on every page.

## Build order

1. Build the evaluation set: 20 to 30 diverse PDFs, including bad scans, two-column books, and books with odd front matter. Label them by hand.
2. Dump LiteParse's raw blocks and font data for them and look at the data before writing any logic.
3. Implement repetition-based clutter detection and page numbers, then heading hierarchy and TOC detection. Measure against your labels.
4. Generate LLM labels for section and page classification, train the small classifiers, and compare them to the LLM on the evaluation set.
5. Build the reader last. It is just a filtered render of the block data.

A caution on your option ranking: a per-page cheap LLM call isn't the worst option on quality. It may well be the best. It is the worst on cost and offline ownership, which is why it should be the teacher and the fallback, not the main path.


