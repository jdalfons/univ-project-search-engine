import time
from datetime import UTC, datetime

import httpx

from app.config import settings
from app.models import Document, Subject


def parse_listing(payload: dict) -> list[Document]:
    return [
        Document(
            source="reddit",
            url=f"https://www.reddit.com{post['permalink']}",
            title=" ".join(post["title"].split()),
            text=" ".join(post.get("selftext", "").split()),
            author=None if post["author"] == "[deleted]" else post["author"],
            published_at=datetime.fromtimestamp(post["created_utc"], UTC).date(),
        )
        for post in (child["data"] for child in payload["data"]["children"])
    ]


class RedditSource:
    name = "reddit"

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client
        self._token = ""
        self._expires_at = 0.0

    async def fetch(self, subject: Subject) -> list[Document]:
        response = await self._client.get(
            f"https://oauth.reddit.com/r/{subject.subreddit}/hot",
            params={"limit": min(settings.max_results_per_query, 100), "raw_json": 1},
            headers={
                "Authorization": f"Bearer {await self._get_token()}",
                "User-Agent": settings.reddit_user_agent,
            },
        )
        response.raise_for_status()
        return parse_listing(response.json())

    async def _get_token(self) -> str:
        if time.monotonic() >= self._expires_at:
            response = await self._client.post(
                "https://www.reddit.com/api/v1/access_token",
                data={"grant_type": "client_credentials"},
                auth=(settings.reddit_client_id, settings.reddit_client_secret),
                headers={"User-Agent": settings.reddit_user_agent},
            )
            response.raise_for_status()
            payload = response.json()
            if "access_token" not in payload:
                raise ValueError(f"Reddit rejected the credentials: {payload.get('error')}")
            self._token = payload["access_token"]
            self._expires_at = time.monotonic() + payload["expires_in"] - 60
        return self._token
