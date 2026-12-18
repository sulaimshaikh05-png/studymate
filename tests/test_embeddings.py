import pytest

pytest.importorskip("sentence_transformers")


def test_embedding_dimension_and_normalisation():
    import numpy as np

    from rag.embeddings import EmbeddingModel

    try:
        model = EmbeddingModel()
        vectors = model.encode(["Artificial Intelligence", "Machine Learning"])
    except Exception as error:  # model download needs internet
        pytest.skip(f"Embedding model unavailable: {error}")

    assert len(vectors) == 2
    assert len(vectors[0]) == 384
    assert abs(np.linalg.norm(vectors[0]) - 1) < 1e-3
