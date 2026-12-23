from dataclasses import dataclass
from datetime import date
from hashlib import sha256


@dataclass(frozen=True)
class Subject:
    slug: str
    name: str
    subreddit: str
    arxiv_category: str


SUBJECTS = {
    s.slug: s
    for s in (
        Subject("astronomy", "Astronomy", "astronomy", "astro-ph*"),
        Subject("biology", "Biology", "biology", "q-bio*"),
        Subject("computer-science", "Computer science", "compsci", "cs.*"),
        Subject("economics", "Economics", "Economics", "econ.*"),
        Subject("geology", "Geology", "geology", "physics.geo-ph"),
        Subject("machine-learning", "Machine learning", "MachineLearning", "cs.LG"),
        Subject("math", "Math", "math", "math.*"),
        Subject("statistics", "Statistics", "statistics", "stat.*"),
    )
}


@dataclass(frozen=True)
class Document:
    source: str
    url: str
    title: str
    text: str
    author: str | None
    published_at: date

    @property
    def content(self) -> str:
        """The text that gets embedded."""
        return f"{self.title}\n{self.text}".strip()

    @property
    def content_hash(self) -> str:
        return sha256(self.content.encode()).hexdigest()
