import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, StringConstraints

from app import ingest
from app.config import settings
from app.db import create_pool
from app.embeddings import MiniLMEmbedder
from app.models import SUBJECTS
from app.search import search

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)

SourceName = Literal["arxiv", "reddit"]


class SubjectOut(BaseModel):
    slug: str
    name: str
    documents: int
    updated_at: datetime | None


class SimilarOut(BaseModel):
    id: int
    source: SourceName
    url: str
    title: str
    score: float


class ResultOut(SimilarOut):
    text: str
    author: str | None
    published_at: date
    similar: list[SimilarOut]


class SeriesOut(BaseModel):
    word: str
    counts: list[int]


class TrendOut(BaseModel):
    years: list[int]
    series: list[SeriesOut]


class SearchOut(BaseModel):
    results: list[ResultOut]
    trend: TrendOut


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.pool = await create_pool(settings.database_url)
    app.state.embedder = await asyncio.to_thread(MiniLMEmbedder)
    task = asyncio.create_task(ingest.run(app.state.pool, app.state.embedder))
    yield
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    await app.state.pool.close()


app = FastAPI(title="Search engine", version="4.0.0", lifespan=lifespan)


@app.get("/api/health")
async def health(request: Request) -> dict[str, str]:
    async with request.app.state.pool.connection() as conn:
        await conn.execute("SELECT 1")
    return {"status": "ok"}


@app.get("/api/subjects")
async def list_subjects(request: Request) -> list[SubjectOut]:
    async with request.app.state.pool.connection() as conn:
        cursor = await conn.execute(
            "SELECT subject, count(*) AS n FROM documents, unnest(subjects) AS subject GROUP BY 1"
        )
        counts = {row["subject"]: row["n"] for row in await cursor.fetchall()}
        cursor = await conn.execute(
            "SELECT subject, max(succeeded_at) AS at FROM syncs GROUP BY subject"
        )
        updated = {row["subject"]: row["at"] for row in await cursor.fetchall()}
    return [
        SubjectOut(slug=s.slug, name=s.name, documents=counts.get(s.slug, 0),
                   updated_at=updated.get(s.slug))
        for s in SUBJECTS.values()
    ]


@app.get("/api/search")
async def search_documents(
    request: Request,
    q: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
        Query(description="Free text; matched by meaning, not by exact words"),
    ],
    subject: str | None = None,
) -> SearchOut:
    if subject is not None and subject not in SUBJECTS:
        raise HTTPException(404, f"Unknown subject: {subject}")
    state = request.app.state
    return SearchOut.model_validate(await search(state.pool, state.embedder, q, subject))
