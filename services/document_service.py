import hashlib
from pathlib import Path

from utils.file_loader import PDFLoader, UnsupportedFileError
from rag.chunker import TextChunker
from rag.embeddings import EmbeddingModel
from rag.vector_store import VectorStore

from config import (
    CHROMA_DB_PATH,
    MAX_FILES,
    MAX_UPLOAD_SIZE_MB,
    SUPPORTED_FILE_TYPES,
)

BATCH_SIZE = 500


def _read_bytes(uploaded_file) -> bytes:
    """Works with Streamlit UploadedFile objects and plain file-likes."""
    if hasattr(uploaded_file, "getvalue"):
        return uploaded_file.getvalue()

    return bytes(uploaded_file.getbuffer())


def _file_size_bytes(uploaded_file) -> int:
    """Fast file size lookup without copying a 50 MB buffer into RAM."""
    size = getattr(uploaded_file, "size", None)
    if isinstance(size, int):
        return size
    return len(_read_bytes(uploaded_file))


class DocumentService:
    """
    Handles the complete document processing pipeline.

    Files are processed in memory (nothing is written to disk), so there
    are no file-name collisions or path-traversal problems.
    """

    def __init__(
        self,
        collection_name=None,
        vector_store=None,
        embedding_model=None
    ):

        self.loader = PDFLoader()
        self.chunker = TextChunker()
        self.embedding_model = embedding_model or EmbeddingModel()
        self.vector_store = vector_store or VectorStore(
            collection_name=collection_name,
            embedding_model=self.embedding_model,
        )

    # ------------------------------------------------------
    @staticmethod
    def signature(uploaded_files) -> str:
        """Content hash of the selected files (detects Streamlit reruns)."""
        digest = hashlib.md5()

        for uploaded_file in uploaded_files:
            digest.update(uploaded_file.name.encode("utf-8"))
            digest.update(_read_bytes(uploaded_file))

        return digest.hexdigest()

    @staticmethod
    def validate(uploaded_files):
        """Return an error message, or None when the upload is acceptable."""
        if not uploaded_files:
            return "Please select at least one file."

        if len(uploaded_files) > MAX_FILES:
            return f"Please upload at most {MAX_FILES} files at a time."

        for uploaded_file in uploaded_files:
            extension = Path(uploaded_file.name).suffix.lower().lstrip(".")

            if extension not in SUPPORTED_FILE_TYPES:
                return (
                    f"'{uploaded_file.name}' is not supported. "
                    f"Allowed types: {', '.join(SUPPORTED_FILE_TYPES)}."
                )

            size_mb = _file_size_bytes(uploaded_file) / (1024 * 1024)

            if size_mb > MAX_UPLOAD_SIZE_MB:
                return (
                    f"'{uploaded_file.name}' is {size_mb:.1f} MB. "
                    f"The limit is {MAX_UPLOAD_SIZE_MB} MB."
                )

        return None

    # ------------------------------------------------------
    def process(self, uploaded_files, progress_callback=None):
        """
        Extract, chunk, embed and index one or more documents.

        The previous document is replaced only AFTER the new one has been
        processed successfully, so a failed upload never wipes your notes.

        ``progress_callback``, if supplied, receives ``(fraction, label)``.
        """

        def report(fraction: float, label: str):
            if progress_callback is not None:
                try:
                    progress_callback(min(max(fraction, 0.0), 1.0), label)
                except Exception:
                    pass

        if not isinstance(uploaded_files, (list, tuple)):
            uploaded_files = [uploaded_files]

        error = self.validate(uploaded_files)

        if error:
            return {"success": False, "message": error}

        chunk_texts, metadatas = [], []
        total_pages = 0
        file_count = len(uploaded_files)

        for idx, uploaded_file in enumerate(uploaded_files):
            report(0.05 + 0.15 * (idx / max(file_count, 1)), f"Extracting text from {uploaded_file.name}...")
            raw_bytes = _read_bytes(uploaded_file)

            try:
                pages = self.loader.extract_pages(raw_bytes, uploaded_file.name)
            except UnsupportedFileError as exc:
                return {
                    "success": False,
                    "message": f"{uploaded_file.name}: {exc}"
                }

            total_pages += len(pages)

            for text, metadata in self.chunker.split_pages(
                pages, source=uploaded_file.name
            ):
                metadata["chunk_index"] = len(chunk_texts)
                chunk_texts.append(text)
                metadatas.append(metadata)

        if not chunk_texts:
            return {
                "success": False,
                "message": (
                    "No text could be extracted. If this is a scanned "
                    "document, install Tesseract OCR or upload a text-based file."
                )
            }

        total_chunks = len(chunk_texts)
        report(0.22, f"Embedding {total_chunks} chunks...")

        def on_embed(done: int, total: int):
            frac = 0.22 + 0.62 * (done / max(total, 1))
            report(frac, f"Embedding chunks ({done}/{total})...")

        try:
            embeddings = self.embedding_model.encode(
                chunk_texts,
                progress_callback=on_embed,
            )
        except TypeError:
            # Backward compatibility for simple fake embedding models in tests
            embeddings = self.embedding_model.encode(chunk_texts)

        report(0.88, f"Indexing {total_chunks} chunks into vector database...")

        # Replace the previous document now that the new one is ready
        self.vector_store.clear_collection()
        self.vector_store.purge_stale_collections()

        for start in range(0, total_chunks, BATCH_SIZE):
            end = start + BATCH_SIZE
            slice_emb = embeddings[start:end]
            emb_list = slice_emb.tolist() if hasattr(slice_emb, "tolist") else [list(map(float, e)) for e in slice_emb]

            self.vector_store.add_documents(
                ids=[f"chunk_{i}" for i in range(start, min(end, total_chunks))],
                embeddings=emb_list,
                documents=chunk_texts[start:end],
                metadatas=metadatas[start:end],
            )

        report(1.0, "Done!")

        return {

            "success": True,

            "file_name": ", ".join(f.name for f in uploaded_files),

            "pages": total_pages,

            "chunks": total_chunks,

            "database": CHROMA_DB_PATH

        }
