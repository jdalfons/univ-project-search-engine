import asyncio
import re
import time
import xml.etree.ElementTree as ET
from datetime import date

import httpx

from app.config import settings
from app.models import Document, Subject

API_URL = "https://export.arxiv.org/api/query"
MIN_INTERVAL = 3.0  # seconds between requests, required by the arXiv API terms of use
ATOM = {"a": "http://www.w3.org/2005/Atom"}


def _clean(value: str | None) -> str:
    return " ".join((value or "").split())


def parse_feed(xml: bytes) -> list[Document]:
    documents = []
    for entry in ET.fromstring(xml).iterfind("a:entry", ATOM):
        url = _clean(entry.findtext("a:id", namespaces=ATOM))
        if "/abs/" not in url:  # arXiv reports query errors as a regular entry
            raise ValueError(f"arXiv error: {_clean(entry.findtext('a:summary', namespaces=ATOM))}")
        authors = [_clean(a.text) for a in entry.iterfind("a:author/a:name", ATOM)]
        documents.append(
            Document(
                source="arxiv",
                # Without the version suffix a revised paper updates its row.
                url=re.sub(r"v\d+$", "", url.replace("http://", "https://")),
                title=_clean(entry.findtext("a:title", namespaces=ATOM)),
                text=_clean(entry.findtext("a:summary", namespaces=ATOM)),
                author=", ".join(authors) or None,
                published_at=date.fromisoformat(
                    entry.findtext("a:published", "", namespaces=ATOM)[:10]
                ),
            )
        )
    return documents


class ArxivSource:
    name = "arxiv"

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client
        self._lock = asyncio.Lock()
        self._last_request = float("-inf")

    async def fetch(self, subject: Subject) -> list[Document]:
        # The most relevant papers give historical depth, the latest ones keep it fresh.
        relevant = await self._query(f'all:"{subject.name.lower()}"', "relevance")
        latest = await self._query(f"cat:{subject.arxiv_category}", "submittedDate")
        return relevant + latest

    async def _query(self, query: str, sort_by: str) -> list[Document]:
        async with self._lock:
            await asyncio.sleep(max(0.0, self._last_request + MIN_INTERVAL - time.monotonic()))
            try:
                response = await self._client.get(
                    API_URL,
                    params={
                        "search_query": query,
                        "sortBy": sort_by,
                        "sortOrder": "descending",
                        "max_results": settings.max_results_per_query,
                    },
                )
            finally:
                self._last_request = time.monotonic()
        response.raise_for_status()
        return parse_feed(response.content)
