Whats the best way to make this project.
book pdfs are pleasant to read in desktop, have to zoom in and move horizontally and vertically in mobile. so pdf->markdown->render it as vertical scrolling experience with variable text size.
No page limit, no size limit.

additional features, not main feature:
- tap and hold words for AI assisted explanation/ask questions.
- text/bg theme customizations.

questions:
1. is this even needed? do people have better solutions?
2. does similar things exist?
3. What's the best way to go about this? do i use a parser or a cheap llm to parse the pdf texts?

---

Convert once per file and cache it.
Tiny models.
My assessment, not sure : ocr if needed -> liteparse (OCRia-nano-1) -> markdown

---

Clutter to filter out:
1. texts at end of every page, can be chapter or book name or something else.
2. page number (should be rendered dynamically, if enabled and stored as data)
3. metadata on begining pages like published by, address, edition year, other texts there logos, urls, etc.
4. table of content. should be stored dynamically and point to real stored page indexes so works on selection.
5. blank pages.
6. ability to skip "introduction", "acknowledgements", "ABOUT THIS EDITION", "TEXTUAL NOTES","WORKS CITED & FURTHER READINGS", "PREFACE", "ENDNOTES" other bullshi like that etc. need to divide between main content and not main content than to hardcode each clutter scenario.
7. empty page with just the name of the book (the 2nd time). or one text writte like "APPENDIX"


---

What should happen:
1. Texts, newlines, headings, all elements to match properly in markdown as a good reading experience.
2. Images, formulas, other complex structures to be shown exactly like it is (in between the markdown maybe clear out a space and show it or render the book in parts where each pure markdown part is separated by these complex pdf elements left untampered but taking width:100% because of symmetry, horizontal scrollbar allowed if needed). that exact portion of the pdf either cropped and fit there cuz i dont know if we can point to it like an image path.

---

Notes:
- I'm not sure what's the proper pipeline. whats the best method, cheap cloud AI or to make/use a local tiny model.
- React Native or Flutter im not sure which one to pick. we do need to make smooth UI.
- There may be other things better than liteparse and ocria-nano idk look for the best optimal thing. We can create a tiny model too, im ready to learn.