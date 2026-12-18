"""Load text from PDF, DOCX, PPTX and TXT files, page by page."""

import io
from pathlib import Path

import pymupdf as fitz  # PyMuPDF

from config import (
    ENABLE_OCR,
    MAX_OCR_PAGES,
    SECTION_SIZE_CHARS,
    SUPPORTED_FILE_TYPES,
)


class UnsupportedFileError(ValueError):
    """Raised for unsupported or unreadable files."""


class PDFLoader:
    """
    Responsible for loading documents and extracting plain text.

    The class name is kept for backwards compatibility; it now also reads
    DOCX, PPTX and TXT files.

    Every loader returns a list of "pages":
        {"page": int, "unit": "Page" | "Slide" | "Section", "text": str}
    """

    # ------------------------------------------------------
    # Public API
    # ------------------------------------------------------
    def extract_pages(self, data: bytes, filename: str):
        """Extract text pages from raw file bytes."""
        extension = Path(filename).suffix.lower().lstrip(".")

        if extension not in SUPPORTED_FILE_TYPES:
            raise UnsupportedFileError(
                f"Unsupported file type '.{extension}'. "
                f"Supported: {', '.join(SUPPORTED_FILE_TYPES)}."
            )

        if extension == "pdf":
            return self._load_pdf(data)

        if extension == "docx":
            return self._load_docx(data)

        if extension == "pptx":
            return self._load_pptx(data)

        return self._load_txt(data)

    def extract_text(self, pdf_path: str) -> str:
        """Extract all text from a file on disk (backwards compatible)."""
        path = Path(pdf_path)

        if not path.exists():
            raise FileNotFoundError(f"File not found: {pdf_path}")

        pages = self.extract_pages(path.read_bytes(), path.name)

        return "\n".join(page["text"] for page in pages)

    @staticmethod
    def count_pages(data: bytes, filename: str, pages=None) -> int:
        """Page/slide/section count for display."""
        if pages is not None:
            return len(pages)

        if Path(filename).suffix.lower() == ".pdf":
            with fitz.open(stream=data, filetype="pdf") as document:
                return len(document)

        return 1

    # ------------------------------------------------------
    # PDF
    # ------------------------------------------------------
    def _load_pdf(self, data: bytes):
        try:
            document = fitz.open(stream=data, filetype="pdf")
        except Exception as error:
            raise UnsupportedFileError(
                "The PDF could not be opened. It may be corrupted."
            ) from error

        if document.needs_pass:
            document.close()
            raise UnsupportedFileError(
                "The PDF is password protected. Remove the password and retry."
            )

        pages = []
        ocr_used = 0

        with document:
            for number, page in enumerate(document, start=1):
                text = page.get_text().strip()

                # Scanned page: try OCR (needs Tesseract on the machine)
                if not text and ENABLE_OCR and ocr_used < MAX_OCR_PAGES:
                    text = self._ocr_page(page)
                    ocr_used += 1

                if text:
                    pages.append(
                        {"page": number, "unit": "Page", "text": text}
                    )

        return pages

    @staticmethod
    def _ocr_page(page) -> str:
        try:
            textpage = page.get_textpage_ocr(
                language="eng", dpi=150, full=True
            )

            return page.get_text(textpage=textpage).strip()
        except Exception:
            # Tesseract not installed or OCR failed: skip silently
            return ""

    # ------------------------------------------------------
    # DOCX / PPTX / TXT
    # ------------------------------------------------------
    def _load_docx(self, data: bytes):
        try:
            from docx import Document

            document = Document(io.BytesIO(data))
        except Exception as error:
            raise UnsupportedFileError(
                "The Word file could not be read."
            ) from error

        paragraphs = [p.text.strip() for p in document.paragraphs]

        for table in document.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    paragraphs.append(" | ".join(cells))

        return self._sections("\n".join(p for p in paragraphs if p))

    def _load_pptx(self, data: bytes):
        try:
            from pptx import Presentation

            presentation = Presentation(io.BytesIO(data))
        except Exception as error:
            raise UnsupportedFileError(
                "The PowerPoint file could not be read."
            ) from error

        pages = []

        for number, slide in enumerate(presentation.slides, start=1):
            lines = []

            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False):
                    lines.append(shape.text_frame.text.strip())

            if slide.has_notes_slide:
                lines.append(slide.notes_slide.notes_text_frame.text.strip())

            text = "\n".join(line for line in lines if line)

            if text:
                pages.append({"page": number, "unit": "Slide", "text": text})

        return pages

    def _load_txt(self, data: bytes):
        for encoding in ("utf-8", "utf-16", "latin-1"):
            try:
                return self._sections(data.decode(encoding))
            except UnicodeError:
                continue

        raise UnsupportedFileError("The text file could not be decoded.")

    @staticmethod
    def _sections(text: str):
        """Split page-less text into numbered sections."""
        text = text.strip()

        if not text:
            return []

        sections, current, size = [], [], 0

        for line in text.splitlines():
            current.append(line)
            size += len(line) + 1

            if size >= SECTION_SIZE_CHARS:
                sections.append("\n".join(current).strip())
                current, size = [], 0

        if current and "\n".join(current).strip():
            sections.append("\n".join(current).strip())

        return [
            {"page": number, "unit": "Section", "text": section}
            for number, section in enumerate(sections, start=1)
        ]
