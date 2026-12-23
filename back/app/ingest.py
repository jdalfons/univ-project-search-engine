"""Keeps the vector store up to date in the background, so no search waits for an external API."""

import asyncio
import gzip
import json
import logging
from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import Protocol

import httpx
from psycopg_pool import AsyncConnectionPool

from app.config import settings
from app.embeddings import Embedder
from app.models import SUBJECTS, Document, Subject
from app.sources.arxiv import ArxivSource
from app.sources.reddit import RedditSource

logger = logging.getLogger(__name__)

BATCH_SIZE = 64


class Source(Protocol):
    name: str

    async def fetch(self, subject: Subject) -> list[Document]: ...


async def store(
    pool: AsyncConnectionPool, embedder: Embedder, subject: str, documents: Iterable[Document]
) -> int:
    """Upsert documents, embedding only the new or modified ones. Returns how many were embedded."""
    by_url = {d.url: d for d in documents}
    async with pool.connection() as conn:
        # Already known documents may show up under one more subject.
        cursor = await conn.execute(
            """
            UPDATE documents
            SET subjects = CASE WHEN %(s)s = ANY(subjects) THEN subjects
                                ELSE array_append(subjects, %(s)s) END
            WHERE url = ANY(%(urls)s)
            RETURNING url, content_hash
            """,
            {"s": subject, "urls": list(by_url)},
        )
        known = {row["url"]: row["content_hash"] for row in await cursor.fetchall()}

    pending = [d for d in by_url.values() if known.get(d.url) != d.content_hash]
    for start in range(0, len(pending), BATCH_SIZE):
        batch = pending[start : start + BATCH_SIZE]
        embeddings = await embedder.embed([d.content for d in batch])
        async with pool.connection() as conn, conn.cursor() as cursor:
            await cursor.executemany(
                """
                INSERT INTO documents
                    (source, url, title, text, author, published_at,
                     subjects, content_hash, embedding)
                VALUES (%s, %s, %s, %s, %s, %s, ARRAY[%s], %s, %s)
                ON CONFLICT (url) DO UPDATE SET
                    title = excluded.title, text = excluded.text, author = excluded.author,
                    content_hash = excluded.content_hash, embedding = excluded.embedding
                """,
                [
                    (d.source, d.url, d.title, d.text, d.author, d.published_at,
                     subject, d.content_hash, embedding)
                    for d, embedding in zip(batch, embeddings, strict=True)
                ],
            )
    return len(pending)


async def load_seed(pool: AsyncConnectionPool, embedder: Embedder, path: Path) -> None:
    """Load the bundled documents that are missing, so the app is useful from the first minute."""
    by_subject: dict[str, list[Document]] = defaultdict(list)
    with gzip.open(path, "rt", encoding="utf-8") as file:
        for line in file:
            row = json.loads(line)
            subject = row.pop("subject")
            row["published_at"] = date.fromisoformat(row["published_at"])
            by_subject[subject].append(Document(**row))

    async with pool.connection() as conn:
        cursor = await conn.execute("SELECT url FROM documents")
        known = {row["url"] for row in await cursor.fetchall()}
    for subject, documents in by_subject.items():
        # A stored document may be fresher than the seed: never overwrite it.
        missing = [d for d in documents if d.url not in known]
        if missing:
            await store(pool, embedder, subject, missing)
            logger.info("Seed: %s documents loaded for %s", len(missing), subject)


async def sync(
    pool: AsyncConnectionPool, embedder: Embedder, source: Source, subject: Subject
) -> None:
    """Download one subject from one source and record the outcome."""
    error = None
    try:
        documents = await source.fetch(subject)
        embedded = await store(pool, embedder, subject.slug, documents)
        logger.info("%s/%s: %s fetched, %s embedded",
                    source.name, subject.slug, len(documents), embedded)
    except Exception as exc:  # one failing source must not stop the others
        error = f"{type(exc).__name__}: {exc}"
        logger.warning("%s/%s failed: %s", source.name, subject.slug, error)
    async with pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO syncs (subject, source, attempted_at, succeeded_at, error)
            VALUES (%(subject)s, %(source)s, now(),
                    CASE WHEN %(error)s::text IS NULL THEN now() END, %(error)s)
            ON CONFLICT (subject, source) DO UPDATE SET
                attempted_at = excluded.attempted_at,
                succeeded_at = coalesce(excluded.succeeded_at, syncs.succeeded_at),
                error = excluded.error
            """,
            {"subject": subject.slug, "source": source.name, "error": error},
        )


async def due_subjects(pool: AsyncConnectionPool, source: str) -> list[Subject]:
    async with pool.connection() as conn:
        cursor = await conn.execute(
            """
            SELECT subject FROM syncs
            WHERE source = %s AND attempted_at > now() - CASE
                WHEN error IS NULL THEN make_interval(secs => %s)
                ELSE make_interval(secs => %s) END
            """,
            (source, settings.refresh_hours * 3600, settings.retry_minutes * 60),
        )
        fresh = {row["subject"] for row in await cursor.fetchall()}
    return [s for slug, s in SUBJECTS.items() if slug not in fresh]


async def _sync_forever(pool: AsyncConnectionPool, embedder: Embedder, source: Source) -> None:
    while True:
        try:
            for subject in await due_subjects(pool, source.name):
                await sync(pool, embedder, source, subject)
        except Exception:  # e.g. the database restarting
            logger.exception("%s: refresh cycle failed", source.name)
        await asyncio.sleep(60)


async def run(pool: AsyncConnectionPool, embedder: Embedder) -> None:
    """Background task: load the seed, then refresh both sources in parallel."""
    try:
        await load_seed(pool, embedder, settings.seed_path)
    except Exception:
        logger.exception("Could not load the seed data")

    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        sources: list[Source] = [ArxivSource(client)]
        if settings.reddit_enabled:
            sources.append(RedditSource(client))
        else:
            logger.info("No Reddit credentials: only the seed data is available for Reddit")
        await asyncio.gather(*(_sync_forever(pool, embedder, s) for s in sources))
