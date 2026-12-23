from datetime import date

import httpx
import pytest

from app.models import SUBJECTS
from app.sources import arxiv
from app.sources.arxiv import ArxivSource, parse_feed
from app.sources.reddit import RedditSource, parse_listing


def feed(*entries: str) -> bytes:
    return f'<feed xmlns="http://www.w3.org/2005/Atom">{"".join(entries)}</feed>'.encode()


PAPER = """<entry><id>http://arxiv.org/abs/1234.5678v2</id><published>2020-05-01T10:00:00Z</published>
<title>Deep\n  nets</title><summary> Line one\nline two </summary>
<author><name>Ada Lovelace</name></author></entry>"""

POST = {"permalink": "/r/math/comments/1/x/", "title": "Primes", "selftext": "Why\n\nprimes?",
        "author": "[deleted]", "created_utc": 1704067200.0}


def test_arxiv_single_author_and_version_are_normalised():
    [doc] = parse_feed(feed(PAPER))
    assert doc.author == "Ada Lovelace"
    assert doc.url == "https://arxiv.org/abs/1234.5678"
    assert doc.title == "Deep nets"
    assert doc.text == "Line one line two"
    assert doc.published_at == date(2020, 5, 1)


def test_arxiv_empty_feed():
    assert parse_feed(feed()) == []


def test_arxiv_error_entry_raises():
    error = "<entry><id>http://arxiv.org/api/errors#x</id><summary>bad query</summary></entry>"
    with pytest.raises(ValueError, match="bad query"):
        parse_feed(feed(error))


async def test_arxiv_requests_are_spaced(monkeypatch):
    monkeypatch.setattr(arxiv, "MIN_INTERVAL", 0.1)
    times = []

    def handler(request):
        times.append(arxiv.time.monotonic())
        return httpx.Response(200, content=feed(PAPER))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await ArxivSource(client).fetch(SUBJECTS["math"])
    assert len(times) == 2
    assert times[1] - times[0] >= 0.09


async def test_arxiv_backs_off_when_throttled(monkeypatch):
    monkeypatch.setattr(arxiv, "MIN_INTERVAL", 0)
    monkeypatch.setattr(arxiv, "BACKOFF", (0.1, 0.1))
    statuses = [429, 503, 200, 200]
    times = []

    def handler(request):
        times.append(arxiv.time.monotonic())
        return httpx.Response(statuses.pop(0), content=feed(PAPER))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        assert len(await ArxivSource(client).fetch(SUBJECTS["math"])) == 2
    assert times[2] - times[0] >= 0.19


async def test_arxiv_gives_up_after_the_last_backoff(monkeypatch):
    monkeypatch.setattr(arxiv, "MIN_INTERVAL", 0)
    monkeypatch.setattr(arxiv, "BACKOFF", (0, 0))
    transport = httpx.MockTransport(lambda request: httpx.Response(429))
    async with httpx.AsyncClient(transport=transport) as client:
        with pytest.raises(httpx.HTTPStatusError):
            await ArxivSource(client).fetch(SUBJECTS["math"])


def test_reddit_listing():
    [doc] = parse_listing({"data": {"children": [{"data": POST}]}})
    assert doc.url == "https://www.reddit.com/r/math/comments/1/x/"
    assert doc.author is None
    assert doc.text == "Why primes?"
    assert doc.published_at == date(2024, 1, 1)


async def test_reddit_reuses_the_token():
    paths = []

    def handler(request):
        paths.append(request.url.path)
        if request.url.path.endswith("access_token"):
            return httpx.Response(200, json={"access_token": "t", "expires_in": 3600})
        assert request.headers["authorization"] == "Bearer t"
        return httpx.Response(200, json={"data": {"children": [{"data": POST}]}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        source = RedditSource(client)
        await source.fetch(SUBJECTS["math"])
        await source.fetch(SUBJECTS["biology"])
    assert paths == ["/api/v1/access_token", "/r/math/hot", "/r/biology/hot"]
