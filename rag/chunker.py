from langchain_text_splitters import RecursiveCharacterTextSplitter

from config import CHUNK_OVERLAP, CHUNK_SIZE


class TextChunker:
    """
    Splits extracted text into smaller chunks
    for RAG.
    """

    def __init__(self, chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP):
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap
        )

    def split_text(self, text: str):
        if not text or not text.strip():
            return []

        return self.splitter.split_text(text)

    def split_pages(self, pages, source: str = ""):
        """
        Chunk a list of pages, keeping page numbers as metadata.

        Returns:
            list of (chunk_text, metadata) tuples
        """
        results = []

        for page in pages:
            for chunk in self.split_text(page["text"]):
                results.append(
                    (
                        chunk,
                        {
                            "source": source,
                            "page": int(page["page"]),
                            "unit": page.get("unit", "Page"),
                        },
                    )
                )

        return results
