Your instinct is right: hardcoding layout rules for every book is a dead end. The core architectural decision is to treat the pipeline as **two distinct stages**: a deterministic, lightweight "structural parser" that handles geometry (headers, footers, page numbers, repetition) without any AI, and a small, local classifier that only runs on ambiguous sections (preface, acknowledgements, appendix) to decide "main content vs. optional." This keeps the heavy lifting cheap and the AI usage minimal, matching your preference for a local, ownable tool.

### 🧱 The Pipeline: Deterministic First, Tiny Model Second

Do not throw an LLM at every page. Most of your clutter list (headers, footers, page numbers, blank pages, repeated book titles) is geometric and repetitive. A local library can handle this reliably and instantly.

**Stage 1: Structural Extraction (No AI)**
Use a lightweight parser to get text with coordinates and page indices. Avoid Docling if you want to keep the app light; it pulls in heavy dependencies . Instead, look at tools like `pdfplumber` (Python) or similar coordinate-aware extractors. You need the bounding boxes of every text block, not just the raw string.

**Stage 2: Geometric Clutter Removal (Deterministic)**
Implement cross-page repetition detection. This is the standard algorithm for headers and footers :
*   **Region Sampling:** For each page, look at the top and bottom margins (e.g., top/bottom 10% of the page height).
*   **Fuzzy Matching:** Compare these regions across a sample of pages (e.g., 10 pages). If the same text (or a pattern like "Page #") appears in the same position on >70% of pages, classify it as a header/footer .
*   **Page Numbers:** Extract numeric patterns in those regions and store them as metadata attached to the page object, rather than rendering them as text.
*   **Blank Pages:** A page is blank if the extracted text body is empty or only contains removed clutter.

**Stage 3: Section Classification (Tiny Local Model)**
This is where you use your tiny model. You do **not** need a per-page LLM call. Once you have removed headers/footers, you have logical blocks of text. Run a local, small text classifier (e.g., a fine-tuned DistilBERT, a tiny Qwen variant, or even a keyword-adjacent heuristic if the model proves too heavy) only on the **first few blocks of a section** to output a binary label: `MAIN_CONTENT` or `OPTIONAL` .
*   **Training Data:** You do not need a massive dataset. Take a few hundred pages of book front/back matter, label them manually, and fine-tune a tiny model. The task is simple: detect the semantic signal of "Acknowledgements," "Preface," "Index," etc.
*   **Fallback:** If the model is uncertain, default to `MAIN_CONTENT`. The user can manually toggle the section visibility later. Do not let the model block the pipeline.

### 📖 Data Organization: The "Page as Section" Model

Your requirement to treat each page as an individual section with an attached `pageNumber` is the correct approach for a reader app. Structure your intermediate JSON like this:

```json
{
  "metadata": { "title": "...", "total_pages": 300 },
  "sections": [
    {
      "page_index": 12,
      "type": "MAIN_CONTENT", // or "OPTIONAL"
      "blocks": [
        { "type": "heading", "text": "Chapter 1", "level": 1 },
        { "type": "paragraph", "text": "It was a dark..." },
        { "type": "image", "src": "data:image/png;base64,..." }
      ]
    }
  ],
  "toc": [
    { "title": "Chapter 1", "page_index": 12, "level": 1 }
  ]
}
```

**Dynamic TOC:** Do not parse the book's printed TOC. Instead, build your own from the `heading` blocks you extract. During extraction, whenever you detect a heading style (large font, bold, etc.), record its `page_index`. This gives you a TOC that points to real, stored page indices, exactly as you wanted.

### 🤖 The Local Tiny Model: Why It Fits

Your constraints (lightweight, ownable forever, no server) make a local model the correct choice over cheap cloud LLM calls. A cloud LLM call per page would be slow, require network connectivity, and incur costs. A tiny local model (1B–3B parameters or a small fine-tuned encoder) can run on a laptop or even a phone . Use it exclusively for the **semantic classification** task (Stage 3), which is much easier than layout analysis. You can even use an existing small model fine-tuned for text classification, or use `llama.cpp`-based inference with a tiny model if you want to avoid PyTorch.

### 📱 Mobile Rendering

Once you have the structured JSON, the rendering part is straightforward and solves your original problem. The app reads the JSON and renders a vertical scroll of text blocks. Since you are not trying to replicate the PDF page layout, text reflows naturally to the screen width, and font size is a simple CSS/renderer variable. The "Reading Mode" concept from browsers is exactly this: stripping layout and presenting a clean text flow . Your tap-and-hold AI feature then operates on the text block level, which is trivial once the content is structured.

### ⚠️ The One Critical Gap: Images and Complex Layouts

The pipeline above works for text-heavy books. If your PDFs contain full-page images, complex tables, or multi-column layouts that must be preserved as images (your point 1 about "deciding if img/complex thing needs to be cropped"), you need a **hybrid** approach. For those specific pages, use a lightweight cropping step: detect non-text regions (images/drawings) using the PDF's internal object structure (not AI) and crop them out as images. Attach those images to the page block. Do not attempt to OCR or re-flow complex visual layouts; preserve them as images within the text flow.

**Summary of your build order:** Extract coordinates → Remove geometric clutter deterministically → Classify sections with a tiny local model → Output structured JSON → Render as vertical text. Skip Docling, skip per-page LLM calls, and keep the AI confined to the one task it is actually needed for.