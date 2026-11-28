LiteParse is an open-source, local document parsing tool launched by LlamaIndex, specifically designed for AI agents and real-time processing pipelines. Its core function is to quickly extract layout-aware text from PDFs, Office documents, and images without relying on cloud services or large language models (LLMs).

### Main Functions and Features

*   **Local and Fast**: Runs entirely locally with no Python dependencies and no network calls required. Its v2.0 version was rewritten in Rust, achieving significant speed improvements—parsing a 457-page, 100MB PDF in just 0.777 seconds.
*   **Preserve Layout Rather Than Guess Structure**: It does not attempt to identify and convert tables into complex Markdown, but instead projects text onto a spatial grid based on the original document layout. This approach is more concise and less error-prone, and LLMs are naturally adept at understanding such spatial layouts.
*   **Multi-format Support**: Directly parses PDFs; for DOCX, XLSX, PPTX, it first converts to PDF via LibreOffice before parsing; for images, it first converts to PDF via ImageMagick and then performs OCR.
*   **Built-in OCR**: Integrates Tesseract.js and automatically triggers OCR for scanned PDFs or images. It also supports connecting to external OCR servers (such as PaddleOCR).
*   **Multi-language and Multi-environment Availability**: In addition to the Node.js and Python libraries, v2.0 also provides WASM versions in Rust, browser, and edge runtime environments.
*   **Agent-friendly**: Provides specific "skills" that can be directly integrated into coding agents like Claude Code, and supports generating page screenshots for deeper visual reasoning by multimodal models.

### Positioning

It can be understood as the **lightweight, open-source local version** of LlamaIndex's commercial product LlamaParse. If you only need to quickly read text from documents and continue reasoning, LiteParse is very suitable; if you need to precisely parse complex tables, generate structured JSON, or pursue the highest accuracy, you should use LlamaParse.

---
**Note**: There are other projects with similar names (such as `lightparse` or `LightParse`), but they are mostly related to CLI argument parsing or specific grammar parser generation, and are not the same as the document parsing tool mentioned above.