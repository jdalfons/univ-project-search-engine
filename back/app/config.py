from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://search:search@localhost:5432/search"
    model_path: Path = Path("/models/all-MiniLM-L6-v2")
    seed_path: Path = Path(__file__).parent.parent / "data" / "seed.jsonl.gz"

    # Optional: without them Reddit keeps serving the seed data only.
    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    reddit_user_agent: str = "search-engine/4.0"

    # How often every subject is downloaded again, and how soon a failure is retried.
    refresh_hours: float = 24
    retry_minutes: float = 15
    max_results_per_query: int = 100

    # Cosine similarity below which a document is not considered a match.
    min_score: float = 0.25
    # Same idea for the "similar content" of a result; documents are closer than short queries.
    min_similarity: float = 0.4

    @property
    def reddit_enabled(self) -> bool:
        return bool(self.reddit_client_id and self.reddit_client_secret)


settings = Settings()
