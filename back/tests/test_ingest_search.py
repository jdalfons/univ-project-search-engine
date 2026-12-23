from datetime import date

import httpx
import pytest

from app import ingest
from app.config import settings
from app.main import app
from app.models import SUBJECTS, Document
from app.search import search, trend_words


def doc(n, title, text="", year=2020, source="arxiv"):
    return Document(source, f"https://example.org/{n}", title, text, None, date(year, 1, 1))


async def rows(pool, sql):
    async with pool.connection() as conn:
        return await (await conn.execute(sql)).fetchall()


async def test_only_new_or_changed_documents_are_embedded(pool, embedder):
    first, second = doc(1, "black holes"), doc(2, "neutron stars")
    assert await ingest.store(pool, embedder, "astronomy", [first, second, first]) == 2
    assert await ingest.store(pool, embedder, "astronomy", [first, second]) == 0
    assert await ingest.store(pool, embedder, "astronomy", [doc(1, "white holes"), second]) == 1
    assert len(embedder.calls) == 3
    titles = {r["title"] for r in await rows(pool, "SELECT title FROM documents")}
    assert titles == {"white holes", "neutron stars"}


async def test_a_document_can_belong_to_several_subjects(pool, embedder):
    for subject in ("math", "statistics", "math"):
        await ingest.store(pool, embedder, subject, [doc(1, "bayes theorem")])
    assert await rows(pool, "SELECT subjects FROM documents") == [
        {"subjects": ["math", "statistics"]}
    ]


async def test_search_ranks_filters_and_finds_the_nearest_neighbours(pool, embedder):
    await ingest.store(pool, embedder, "astronomy", [
        doc(1, "black holes"), doc(2, "black holes merging"), doc(3, "galaxy rotation")])
    await ingest.store(pool, embedder, "geology", [doc(4, "black holes in basalt rock")])

    found = await search(pool, embedder, "black holes", "astronomy")
    assert [r["title"] for r in found["results"]] == ["black holes", "black holes merging"]
    assert found["results"][0]["similar"][0]["title"] == "black holes merging"
    assert all(r["id"] not in {s["id"] for s in r["similar"]} for r in found["results"])

    everywhere = await search(pool, embedder, "black holes", None)
    assert len(everywhere["results"]) == 3


async def test_trend_counts_whole_words_and_fills_missing_years(pool, embedder):
    await ingest.store(pool, embedder, "biology", [
        doc(1, "Cell and cell", "a cell", 2018), doc(2, "cellular cell", year=2020)])
    trend = (await search(pool, embedder, "the Cell", "biology"))["trend"]
    assert trend == {"years": [2018, 2019, 2020], "series": [{"word": "cell", "counts": [3, 0, 1]}]}


def test_trend_words():
    assert trend_words("The Bayes of the bayes, AI!") == ["bayes", "ai"]


class FlakySource:
    name = "arxiv"
    error: Exception | None = None

    async def fetch(self, subject):
        if self.error:
            raise self.error
        return [doc(1, "ok")]


async def test_failed_sync_is_recorded_and_keeps_the_last_success(pool, embedder, monkeypatch):
    source, subject = FlakySource(), SUBJECTS["math"]
    assert subject in await ingest.due_subjects(pool, "arxiv")
    await ingest.sync(pool, embedder, source, subject)
    assert subject not in await ingest.due_subjects(pool, "arxiv")

    source.error = RuntimeError("down")
    await ingest.sync(pool, embedder, source, subject)
    [row] = await rows(pool, "SELECT succeeded_at, error FROM syncs")
    assert row["succeeded_at"] is not None
    assert row["error"] == "RuntimeError: down"

    monkeypatch.setattr(settings, "retry_minutes", 0)
    assert subject in await ingest.due_subjects(pool, "arxiv")


async def test_seed_does_not_overwrite_stored_documents(pool, embedder):
    await ingest.load_seed(pool, embedder, settings.seed_path)
    assert len(embedder.calls) == 1600
    await rows(pool, "UPDATE documents SET title = 'fresher', content_hash = 'x' RETURNING id")
    await ingest.load_seed(pool, embedder, settings.seed_path)
    assert len(embedder.calls) == 1600


@pytest.fixture
async def client(pool, embedder):
    app.state.pool, app.state.embedder = pool, embedder
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def test_api(client, pool, embedder):
    await ingest.store(pool, embedder, "math", [doc(1, "prime numbers")])
    subjects = (await client.get("/api/subjects")).json()
    assert {s["slug"]: s["documents"] for s in subjects}["math"] == 1
    body = (await client.get("/api/search", params={"q": "prime", "subject": "math"})).json()
    assert body["results"][0]["title"] == "prime numbers"
    assert (await client.get("/api/health")).status_code == 200


@pytest.mark.parametrize(
    ("params", "status"),
    [({}, 422), ({"q": "   "}, 422), ({"q": "x" * 201}, 422), ({"q": "x", "subject": "no"}, 404)],
)
async def test_api_rejects_bad_input(client, params, status):
    assert (await client.get("/api/search", params=params)).status_code == status
