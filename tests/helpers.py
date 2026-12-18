"""Shared test helpers (fakes). No network, API key or model download needed."""


import hashlib
import pymupdf as fitz
import numpy as np


class FakeEmbedding:
    """Deterministic bag-of-words embedder (normalised, 1024 dims)."""

    def encode(self, texts):
        vectors = []

        for text in texts:
            vector = np.zeros(1024)

            for word in text.lower().split():
                slot = int(hashlib.md5(word.encode()).hexdigest(), 16) % 1024
                vector[slot] += 1

            norm = np.linalg.norm(vector)
            vectors.append(vector / norm if norm else vector)

        return np.array(vectors)


class FakeProvider:
    """Stands in for AIProvider: returns canned replies."""

    def __init__(self, reply="", replies=None):
        self.replies = list(replies) if replies else [reply]
        self.prompts = []

    def _next(self):
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]

    def invoke(self, prompt, provider="auto", task=None):
        self.prompts.append(prompt)
        return self._next()

    def stream(self, prompt, provider="auto", task=None):
        self.prompts.append(prompt)
        yield from self._next().split(" ")

    def invoke_json(self, prompt, validator=None, provider="auto", task=None, retries=2):
        from agents.ai_provider import AIProvider

        self.prompts.append(prompt)
        # reuse the real retry/parse logic
        real = AIProvider.__new__(AIProvider)
        real.invoke = lambda p, provider="auto", task=None: self._next()
        return AIProvider.invoke_json(real, prompt, validator, provider, task, retries)


def make_pdf_bytes(pages):
    document = fitz.open()

    for text in pages:
        page = document.new_page()
        if text:
            page.insert_text((72, 72), text)

    data = document.tobytes()
    document.close()

    return data


class FakeUpload:
    """Minimal stand-in for Streamlit's UploadedFile."""

    def __init__(self, name, data):
        self.name = name
        self._data = data

    def getvalue(self):
        return self._data

    def getbuffer(self):
        return memoryview(self._data)


def store_chunks(store, texts, source="notes.pdf"):
    """Index texts directly into a VectorStore."""
    embeddings = store.embedding_model.encode(texts)

    store.add_documents(
        ids=[f"chunk_{i}" for i in range(len(texts))],
        embeddings=[list(map(float, e)) for e in embeddings],
        documents=texts,
        metadatas=[
            {"source": source, "page": i + 1, "unit": "Page", "chunk_index": i}
            for i in range(len(texts))
        ],
    )
