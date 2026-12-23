import re
from collections import defaultdict

from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool

from app.config import settings
from app.embeddings import Embedder

MAX_RESULTS = 15
MAX_SIMILAR = 3
MAX_TREND_WORDS = 5

STOPWORDS = frozenset(
    """a about after all also an and any are as at be been before between both but by can could did
    do does for from had has have he her his how i if in into is it its me more most my no not of on
    or our over she should so some such than that the their them then there these they this those to
    under up was we were what when where which while who why will with would you your""".split()
)


def trend_words(query: str) -> list[str]:
    words = (w.lower() for w in re.findall(r"\w+", query))
    return list(dict.fromkeys(w for w in words if len(w) > 1 and w not in STOPWORDS))[
        :MAX_TREND_WORDS
    ]


async def _matches(conn: AsyncConnection, embedding, subject: str | None) -> list[dict]:
    where = "WHERE subjects @> ARRAY[%(subject)s]" if subject else ""
    cursor = await conn.execute(
        f"""
        SELECT id, source, url, title, text, author, published_at,
               1 - (embedding <=> %(embedding)s) AS score
        FROM documents {where}
        ORDER BY embedding <=> %(embedding)s
        LIMIT {MAX_RESULTS}
        """,
        {"embedding": embedding, "subject": subject},
    )
    return [row for row in await cursor.fetchall() if row["score"] >= settings.min_score]


async def _similar(conn: AsyncConnection, ids: list[int]) -> dict[int, list[dict]]:
    cursor = await conn.execute(
        f"""
        SELECT origin.id AS origin_id, near.*
        FROM documents origin
        CROSS JOIN LATERAL (
            SELECT id, source, url, title, 1 - (embedding <=> origin.embedding) AS score
            FROM documents
            WHERE id <> origin.id
            ORDER BY embedding <=> origin.embedding
            LIMIT {MAX_SIMILAR}
        ) near
        WHERE origin.id = ANY(%s) AND near.score >= %s
        ORDER BY origin.id, near.score DESC
        """,
        (ids, settings.min_similarity),
    )
    similar = defaultdict(list)
    for row in await cursor.fetchall():
        similar[row.pop("origin_id")].append(row)
    return similar


async def _trend(conn: AsyncConnection, words: list[str], subject: str | None) -> dict:
    """Occurrences of every keyword per publication year."""
    if not words:
        return {"years": [], "series": []}
    where = "WHERE subjects @> ARRAY[%(subject)s]" if subject else ""
    # Words only contain \w characters, so they are safe inside the regular expression.
    cursor = await conn.execute(
        f"""
        SELECT extract(year FROM published_at)::int AS year, word,
               sum(regexp_count(title || ' ' || text, '\\m' || word || '\\M', 1, 'i'))::int AS count
        FROM documents, unnest(%(words)s::text[]) AS word
        {where}
        GROUP BY year, word
        """,
        {"words": words, "subject": subject},
    )
    counts = {(row["word"], row["year"]): row["count"] for row in await cursor.fetchall()}
    if not any(counts.values()):
        return {"years": [], "series": []}
    present = [year for _, year in counts]
    years = list(range(min(present), max(present) + 1))
    return {
        "years": years,
        "series": [{"word": w, "counts": [counts.get((w, y), 0) for y in years]} for w in words],
    }


async def search(
    pool: AsyncConnectionPool, embedder: Embedder, query: str, subject: str | None
) -> dict:
    [embedding] = await embedder.embed([query])
    async with pool.connection() as conn:
        results = await _matches(conn, embedding, subject)
        similar = await _similar(conn, [r["id"] for r in results]) if results else {}
        trend = await _trend(conn, trend_words(query), subject)
    return {
        "results": [{**r, "similar": similar.get(r["id"], [])} for r in results],
        "trend": trend,
    }
