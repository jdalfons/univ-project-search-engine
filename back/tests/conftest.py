import hashlib
import os
import re

import numpy as np
import pytest

from app.db import EMBEDDING_DIM, create_pool

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://search:search@localhost:5432/search_test"
)


class FakeEmbedder:
    """Deterministic bag of words, so the tests need no model. Records what it embeds."""

    def __init__(self):
        self.calls: list[str] = []

    async def embed(self, texts):
        self.calls += texts
        return [self._vector(t) for t in texts]

    @staticmethod
    def _vector(text):
        vector = np.zeros(EMBEDDING_DIM, dtype=np.float32)
        for word in re.findall(r"\w+", text.lower()):
            vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % EMBEDDING_DIM] += 1
        return vector / max(np.linalg.norm(vector), 1e-9)


@pytest.fixture
def embedder():
    return FakeEmbedder()


@pytest.fixture
async def pool():
    pool = await create_pool(TEST_DATABASE_URL)
    async with pool.connection() as conn:
        await conn.execute("TRUNCATE documents, syncs")
    yield pool
    await pool.close()
