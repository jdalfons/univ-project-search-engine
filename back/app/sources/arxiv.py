import asyncio
import logging
import re
import time
import xml.etree.ElementTree as ET
from datetime import date

import httpx

from app.config import settings
from app.models import Document, Subject

logger = logging.getLogger(__name__)

API_URL = "https://export.arxiv.org/api/query"
MIN_INTERVAL = 3.0  # seconds between requests, required by the arXiv API terms of use
# Waits after arXiv answers "too many requests" or "unavailable", which it does quite often.
BACKOFF = (20.0, 60.0, 180.0)
MAX_WAIT = 600.0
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
        self._next_request = 0.0

    async def fetch(self, subject: Subject) -> list[Document]:
        # The most relevant papers give historical depth, the latest ones keep it fresh.
        relevant = await self._query(f'all:"{subject.name.lower()}"', "relevance")
        latest = await self._query(f"cat:{subject.arxiv_category}", "submittedDate")
        return relevant + latest

    async def _query(self, query: str, sort_by: str) -> list[Document]:
        params = {
            "search_query": query,
            "sortBy": sort_by,
            "sortOrder": "descending",
            "max_results": settings.max_results_per_query,
        }
        # The lock is held while backing off: every other request would be rejected too.
        async with self._lock:
            for backoff in (*BACKOFF, None):
                await asyncio.sleep(max(0.0, self._next_request - time.monotonic()))
                try:
                    response = await self._client.get(API_URL, params=params)
                finally:
                    self._next_request = time.monotonic() + MIN_INTERVAL
                if response.status_code not in (429, 503) or backoff is None:
                    break
                retry_after = response.headers.get("retry-after", "")
                wait = max(backoff, float(retry_after) if retry_after.isdecimal() else 0)
                wait = min(wait, MAX_WAIT)
                logger.info("arXiv answered %s, waiting %ss", response.status_code, wait)
                self._next_request = time.monotonic() + wait
        response.raise_for_status()
        return parse_feed(response.content)
