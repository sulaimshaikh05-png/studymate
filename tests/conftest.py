"""Pytest fixtures."""

import pytest

from tests.helpers import FakeEmbedding, FakeUpload, make_pdf_bytes


@pytest.fixture
def fake_embedding():
    return FakeEmbedding()


@pytest.fixture
def make_store(tmp_path, fake_embedding):
    from rag.vector_store import VectorStore

    def _make(name="studymate_test"):
        return VectorStore(
            collection_name=name,
            persist_path=tmp_path / "chroma",
            embedding_model=fake_embedding,
        )

    return _make


@pytest.fixture
def pdf_upload():
    def _make(
        name="notes.pdf",
        pages=(
            "Photosynthesis converts light into energy.",
            "Mitochondria produce ATP in cells.",
        ),
    ):
        return FakeUpload(name, make_pdf_bytes(pages))

    return _make
