Whats the best way to make this project.
book pdfs are pleasant to read in desktop, have to zoom in and move horizontally and vertically in mobile. so pdf->markdown->render it as vertical scrolling experience with variable text size.
Clean blog reading like experience.


Additional features, not main feature:
- tap and hold words for AI assisted explanation/ask questions.
- text/bg theme customizations.

---

Clutter to filter out/make optional to read (just marking as optional is enough):
1. texts at end of every page, can be chapter or book name or something else.
2. page number (should be rendered dynamically, if enabled and stored as data)
3. metadata on begining pages like published by, address, edition year, other texts there logos, urls, etc.
4. table of content. should be stored dynamically and point to real stored page indexes so works on selection.
5. blank pages.
6. ability to skip "introduction", "acknowledgements", "ABOUT THIS EDITION", "TEXTUAL NOTES","WORKS CITED & FURTHER READINGS", "PREFACE", "ENDNOTES" other bullshi like that etc. need to divide between main content and not main content than to hardcode each clutter scenario.
7. empty page with just the name of the book (the 2nd time). or one text writte like "APPENDIX"


---

Notes:
- I'm not sure what's the proper pipeline. whats the best method, cheap cloud AI or to make/use a local tiny model.
- There may be other things better than liteparse and ocria-nano idk look for the best optimal thing. We can create a tiny model too, im ready to learn.
- The tiny models will make life so much easier, let's focus on those if needed.
- Hardcoding solutions for different layout, content scenario will only pollute the codebase, we are not going to make million different sollutions. Pipeline to process the file should be there, clutter identification and filtering, main content identification all are needed and need proper solutions (may not be hardcoded matchers or deterministic)
- Fonts don't matter no need to store or worry about it.
- Treat each "page" as an individual section with attached pageNumber (linking to original file pg number), other data.
- Docling does almost same thing but its super heavy for an app and I will need to host it on my server. Good option but I want light weight local thing people can own forever.


3 options(my research. Not limited to these), worst to best:
1. cheap llm call per page.
2. Take help from server to analyze pages and form extractor function.
3. Local tiny models.

Parts till now (high to low priority):
1. Files -> some stage where its operatable by code, for clutter remival, layout recognition, extraction etc -> organizing formatted content into distinct elements (not restricted to markdown). Deciding if img/complex thing needs to be cropped and preserved.
2. Clutter recognition and removal. things that repeat on multiple pages, header footer page number, watermarks, etc.
3. Main content yes/no classifier, for optional sections like acknowledgement, preface, etc.
4. Use heading hierarchy to form dynamic TOC. Ignore original TOC (so figure out TOC sections and ignore, not optional)


---

prototype to be made and verified first then use that logic in a mobile flutter app.