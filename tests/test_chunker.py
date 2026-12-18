from rag.chunker import TextChunker


def test_empty_text_gives_no_chunks():
    assert TextChunker().split_text("") == []
    assert TextChunker().split_text("   \n ") == []


def test_long_text_is_split_with_limit():
    chunker = TextChunker(chunk_size=200, chunk_overlap=20)
    chunks = chunker.split_text("word " * 500)

    assert len(chunks) > 1
    assert all(len(c) <= 200 for c in chunks)


def test_split_pages_keeps_page_numbers():
    pages = [
        {"page": 1, "unit": "Page", "text": "alpha " * 10},
        {"page": 3, "unit": "Slide", "text": "beta " * 10},
    ]

    result = TextChunker(chunk_size=500, chunk_overlap=0).split_pages(pages, "f.pdf")

    assert [m["page"] for _, m in result] == [1, 3]
    assert result[1][1]["unit"] == "Slide"
    assert result[0][1]["source"] == "f.pdf"
