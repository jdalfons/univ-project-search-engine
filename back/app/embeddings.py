import asyncio
from collections.abc import Sequence
from typing import Protocol

import numpy as np
from fastembed import TextEmbedding

from app.config import settings


class Embedder(Protocol):
    async def embed(self, texts: Sequence[str]) -> list[np.ndarray]: ...


class MiniLMEmbedder:
    """all-MiniLM-L6-v2 on ONNX Runtime: 384 dimensions, runs on CPU without any API key."""

    def __init__(self) -> None:
        self._model = TextEmbedding(
            "sentence-transformers/all-MiniLM-L6-v2",
            specific_model_path=str(settings.model_path),
        )

    async def embed(self, texts: Sequence[str]) -> list[np.ndarray]:
        # Inference is CPU bound: keep it off the event loop so searches stay responsive.
        return await asyncio.to_thread(lambda: list(self._model.embed(texts, batch_size=16)))
