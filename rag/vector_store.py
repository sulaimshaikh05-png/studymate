import sys
import threading
import time

# ChromaDB needs SQLite >= 3.35. Some hosts (e.g. Streamlit Cloud) ship an
# older one, so use the bundled pysqlite3 when it is installed.
try:  # pragma: no cover - depends on the host
    import pysqlite3  # noqa: F401

    sys.modules["sqlite3"] = sys.modules.pop("pysqlite3")
except ImportError:
    pass

import chromadb  # noqa: E402
import numpy as np  # noqa: E402

from config import (  # noqa: E402
    CHROMA_DB_PATH,
    COLLECTION_PREFIX,
    MAX_CONTEXT_CHARS,
    MMR_FETCH_MULTIPLIER,
    MMR_LAMBDA,
    RETRIEVAL_MAX_DISTANCE,
    RETRIEVAL_TOP_K,
    STALE_COLLECTION_HOURS,
)

from rag.embeddings import EmbeddingModel  # noqa: E402


_CHROMA_LOCK = threading.Lock()
_CHROMA_CLIENTS: dict[str, object] = {}


def _get_chroma_client(persist_path: str):
    """Thread-safe shared PersistentClient per path (prevents tenant race errors)."""
    with _CHROMA_LOCK:
        client = _CHROMA_CLIENTS.get(persist_path)
        if client is None:
            client = chromadb.PersistentClient(path=persist_path)
            _CHROMA_CLIENTS[persist_path] = client
        return client


class VectorStore:
    """
    Stores and retrieves document embeddings using ChromaDB.

    Each browser session uses its own collection (``collection_name``),
    so one user's upload never overwrites another user's document.
    """

    def __init__(
        self,
        collection_name=None,
        persist_path=CHROMA_DB_PATH,
        embedding_model=None
    ):

        if collection_name is None:
            from utils.session import get_collection_name

            collection_name = get_collection_name()

        self.collection_name = collection_name

        self.client = _get_chroma_client(str(persist_path))

        self.embedding_model = embedding_model or EmbeddingModel()

        self.collection = self._create_collection()

    # ------------------------------------------------------
    # Collection management
    # ------------------------------------------------------
    def _create_collection(self):
        with _CHROMA_LOCK:
            return self.client.get_or_create_collection(
                name=self.collection_name,
                metadata={
                    "hnsw:space": "cosine",
                    "created_at": time.time(),
                },
            )

    def clear_collection(self):
        """
        Remove all previously uploaded documents of this session.
        """

        try:
            self.client.delete_collection(
                name=self.collection_name
            )
        except Exception:
            pass

        self.collection = self._create_collection()

    def purge_stale_collections(self, max_age_hours=STALE_COLLECTION_HOURS):
        """Delete collections of old sessions so the disk does not fill up."""
        cutoff = time.time() - max_age_hours * 3600

        try:
            collections = self.client.list_collections()
        except Exception:
            return 0

        removed = 0

        for entry in collections:
            # chromadb < 0.6 returns Collection objects, newer versions names
            name = entry if isinstance(entry, str) else entry.name

            if name == self.collection_name:
                continue

            if not name.startswith(f"{COLLECTION_PREFIX}_"):
                continue

            try:
                metadata = self.client.get_collection(name=name).metadata or {}
            except Exception:
                continue

            created = metadata.get("created_at")

            # Unknown age -> never delete (it may belong to an active user)
            if created is None:
                continue

            if created < cutoff:
                try:
                    self.client.delete_collection(name=name)
                    removed += 1
                except Exception:
                    continue

        return removed

    def count(self) -> int:
        return self.collection.count()

    def is_empty(self) -> bool:
        return self.count() == 0

    # ------------------------------------------------------
    # Write
    # ------------------------------------------------------
    def add_documents(
        self,
        ids,
        embeddings,
        documents,
        metadatas=None
    ):

        self.collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas
        )

    # ------------------------------------------------------
    # Read
    # ------------------------------------------------------
    def get_all_chunks(self):
        """
        Return every chunk in original document order.

        Chroma does not guarantee ordering, so chunks are sorted by the
        ``chunk_index`` stored in their metadata.
        """
        results = self.collection.get(include=["documents", "metadatas"])

        documents = results.get("documents") or []
        metadatas = results.get("metadatas") or [{}] * len(documents)

        chunks = [
            {"text": text, "metadata": metadata or {}}
            for text, metadata in zip(documents, metadatas)
        ]

        chunks.sort(key=lambda c: c["metadata"].get("chunk_index", 0))

        return chunks

    def get_context(self, max_chars=MAX_CONTEXT_CHARS):
        """
        Build lecture text that fits in ``max_chars``.

        When the document is longer than the limit, chunks are sampled
        evenly across the WHOLE document (not just the first pages).

        Returns:
            dict with ``text``, ``chunks_used``, ``chunks_total``,
            ``characters`` and ``sampled`` (bool)
        """
        chunks = self.get_all_chunks()
        total = len(chunks)

        if total == 0:
            return {
                "text": "",
                "chunks_used": 0,
                "chunks_total": 0,
                "characters": 0,
                "sampled": False,
                "chunks": [],
            }

        separator = "\n\n"
        full_length = sum(len(c["text"]) for c in chunks) + len(separator) * (total - 1)

        selected = chunks
        sampled = False

        if full_length > max_chars:
            sampled = True
            average = max(full_length / total, 1)
            keep = max(int(max_chars // (average + len(separator))), 1)
            positions = np.linspace(0, total - 1, num=min(keep, total))
            indices = sorted({int(round(p)) for p in positions})
            selected = [chunks[i] for i in indices]

        text = separator.join(c["text"] for c in selected)

        return {
            "text": text[:max_chars],
            "chunks_used": len(selected),
            "chunks_total": total,
            "characters": full_length,
            "sampled": sampled,
            "chunks": selected,
        }

    def search(
        self,
        query,
        n_results=RETRIEVAL_TOP_K,
        max_distance=RETRIEVAL_MAX_DISTANCE,
        use_mmr=True
    ):
        """
        Semantic search.

        * Chunks farther than ``max_distance`` (cosine) are dropped so
          unrelated questions do not return random text.
        * MMR re-ranking removes near-duplicate chunks and adds diversity.
        """

        total = self.count()

        if total == 0:
            return {"documents": [], "ids": [], "distances": [], "metadatas": []}

        fetch = min(total, n_results * MMR_FETCH_MULTIPLIER if use_mmr else n_results)

        query_embedding = np.asarray(
            self.embedding_model.encode([query])[0], dtype=float
        )

        results = self.collection.query(
            query_embeddings=[query_embedding.tolist()],
            n_results=fetch,
            include=["documents", "metadatas", "distances", "embeddings"],
        )

        documents = results["documents"][0]
        ids = results["ids"][0]
        distances = results["distances"][0]
        metadatas = results["metadatas"][0]
        embeddings = np.asarray(results["embeddings"][0], dtype=float)

        keep = [i for i, d in enumerate(distances) if d <= max_distance]

        if use_mmr and len(keep) > 1:
            keep = self._mmr(
                query_embedding, embeddings, keep, distances, n_results
            )
        else:
            keep = keep[:n_results]

        return {
            "documents": [documents[i] for i in keep],
            "ids": [ids[i] for i in keep],
            "distances": [distances[i] for i in keep],
            "metadatas": [metadatas[i] or {} for i in keep],
        }

    @staticmethod
    def _mmr(query_embedding, embeddings, candidates, distances, top_k):
        """Maximal Marginal Relevance selection over candidate indices."""
        vectors = embeddings
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        vectors = vectors / np.where(norms == 0, 1, norms)

        relevance = {i: 1.0 - distances[i] for i in candidates}

        selected = []
        remaining = list(candidates)

        while remaining and len(selected) < top_k:
            if not selected:
                best = max(remaining, key=lambda i: relevance[i])
            else:
                def score(i):
                    redundancy = max(
                        float(vectors[i] @ vectors[j]) for j in selected
                    )
                    return (
                        MMR_LAMBDA * relevance[i]
                        - (1 - MMR_LAMBDA) * redundancy
                    )

                best = max(remaining, key=score)

            selected.append(best)
            remaining.remove(best)

        return selected
