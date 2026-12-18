import io

import pytest

from tests.helpers import make_pdf_bytes
from utils.file_loader import PDFLoader, UnsupportedFileError


def test_pdf_pages_are_numbered_and_blank_pages_skipped():
    data = make_pdf_bytes(["First page text", "", "Third page text"])

    pages = PDFLoader().extract_pages(data, "a.pdf")

    assert [p["page"] for p in pages] == [1, 3]
    assert "First page" in pages[0]["text"]


def test_corrupt_pdf_gives_friendly_error():
    with pytest.raises(UnsupportedFileError):
        PDFLoader().extract_pages(b"not a pdf", "a.pdf")


def test_unsupported_extension():
    with pytest.raises(UnsupportedFileError):
        PDFLoader().extract_pages(b"x", "a.exe")


def test_txt_is_split_into_sections():
    text = "\n".join(f"line {i} " + "x" * 50 for i in range(200))

    pages = PDFLoader().extract_pages(text.encode(), "a.txt")

    assert len(pages) > 1
    assert pages[0]["unit"] == "Section"


def test_docx_and_pptx_are_read():
    from docx import Document
    from pptx import Presentation

    doc = Document()
    doc.add_paragraph("Neural networks learn weights.")
    buffer = io.BytesIO()
    doc.save(buffer)

    pages = PDFLoader().extract_pages(buffer.getvalue(), "a.docx")
    assert "Neural networks" in pages[0]["text"]

    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[5])
    slide.shapes.title.text = "Gradient descent"
    buffer = io.BytesIO()
    presentation.save(buffer)

    pages = PDFLoader().extract_pages(buffer.getvalue(), "a.pptx")
    assert pages[0]["unit"] == "Slide"
    assert "Gradient descent" in pages[0]["text"]


def test_extract_text_from_path(tmp_path):
    path = tmp_path / "lecture.pdf"
    path.write_bytes(make_pdf_bytes(["Hello lecture"]))

    assert "Hello lecture" in PDFLoader().extract_text(str(path))

    with pytest.raises(FileNotFoundError):
        PDFLoader().extract_text(str(tmp_path / "missing.pdf"))
