import logging
import os
import threading

from config import EMBEDDING_MODEL

logger = logging.getLogger(__name__)

_MODEL_LOCK = threading.Lock()
_LOADED_MODELS: dict[str, object] = {}


def _load_model(model_name: str):
    """
    Load the SentenceTransformer once per process in a thread-safe way.

    * Tries ``local_files_only=True`` first so cached models load in ~0.1s
      instead of stalling 10-30s checking HuggingFace Hub over the network.
    * Caps PyTorch CPU threads so encoding big textbooks never starves
      Streamlit's web server / WebSocket loop.
    """
    with _MODEL_LOCK:
        cached = _LOADED_MODELS.get(model_name)
        if cached is not None:
            return cached

        try:
            import torch

            cores = os.cpu_count() or 2
            torch.set_num_threads(max(1, min(4, cores // 2 or 1)))
        except Exception:
            pass

        from sentence_transformers import SentenceTransformer

        try:
            model = SentenceTransformer(model_name, local_files_only=True)
        except Exception as error:
            logger.info("Local cache miss for %s (%s); downloading...", model_name, error)
            model = SentenceTransformer(model_name)

        _LOADED_MODELS[model_name] = model
        return model


class EmbeddingModel:
    """Generates normalised vector embeddings for text chunks."""

    def __init__(self, model_name: str = EMBEDDING_MODEL):
        self.model_name = model_name

    @property
    def model(self):
        return _load_model(self.model_name)

    def encode(self, texts, batch_size: int = 32, progress_callback=None):
        """Encode ``texts`` in batches with optional ``(done, total)`` progress."""
        items = list(texts)
        total = len(items)
        if total == 0:
            return []

        if progress_callback is None or total <= batch_size:
            vectors = self.model.encode(
                items,
                batch_size=batch_size,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            if progress_callback is not None:
                progress_callback(total, total)
            return vectors

        import numpy as np

        batches = []
        done = 0
        for start in range(0, total, batch_size):
            batch = items[start : start + batch_size]
            vec = self.model.encode(
                batch,
                batch_size=batch_size,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            batches.append(np.asarray(vec))
            done += len(batch)
            progress_callback(done, total)

        return np.vstack(batches)
