lets discuss the logistics of project idea I have whats the best way to do this.
book pdfs are pleasant to read in desktop, have to zoom in and move horizontally and vertically in mobile. so pdf->markdown->render it as vertical scrolling experience with variable text size.
No page limit, no size limit.

additional features, not main feature:
- tap and hold words for AI assisted explanation/ ask questions.
- text/bg theme customizations.

questions:
1. is this even needed? do people have better solutions?
2. does similar things exist?
3. whats the best way to go about this? do i use a parser or a cheap llm to parse the pdf texts?


---

Convert once per file and cache it.
Tiny models.


ocr if needed -> liteparse (OCRia-nano-1) -> markdown
