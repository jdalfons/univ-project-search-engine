from pgvector.psycopg import register_vector_async
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

EMBEDDING_DIM = 384  # all-MiniLM-L6-v2

SCHEMA = f"""
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS documents (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source       text NOT NULL CHECK (source IN ('arxiv', 'reddit')),
    url          text NOT NULL UNIQUE,
    title        text NOT NULL,
    text         text NOT NULL,
    author       text,
    published_at date NOT NULL,
    subjects     text[] NOT NULL,
    content_hash text NOT NULL,
    embedding    vector({EMBEDDING_DIM}) NOT NULL
);
CREATE INDEX IF NOT EXISTS documents_embedding_idx
    ON documents USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS documents_subjects_idx ON documents USING gin (subjects);

CREATE TABLE IF NOT EXISTS syncs (
    subject      text NOT NULL,
    source       text NOT NULL,
    attempted_at timestamptz NOT NULL,
    succeeded_at timestamptz,
    error        text,
    PRIMARY KEY (subject, source)
);
"""


async def _configure(conn: AsyncConnection) -> None:
    await register_vector_async(conn)
    # Keep scanning the index until LIMIT is met, even when a subject filter discards rows.
    await conn.execute("SET hnsw.iterative_scan = strict_order")
    await conn.commit()


async def create_pool(url: str) -> AsyncConnectionPool:
    async with await AsyncConnection.connect(url, autocommit=True) as conn:
        await conn.execute(SCHEMA)
    pool = AsyncConnectionPool(
        url, min_size=2, max_size=10, open=False,
        configure=_configure, kwargs={"row_factory": dict_row},
    )
    await pool.open(wait=True)
    return pool
