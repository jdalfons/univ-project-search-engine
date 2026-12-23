# Search engine

Semantic search over Reddit and arXiv on a single page: pick a subject, type some keywords and get
the closest articles, similar content for each one, and how your words evolved over the years.
No accounts, no login.

## Run it

You only need Docker:

```bash
docker compose up --build
```

Then open <http://localhost:3000>. The first start indexes the 1,600 bundled documents, which takes
under a minute; subjects become searchable as they are indexed.

arXiv needs no credentials. To download new Reddit posts too, create a "script" app at
<https://www.reddit.com/prefs/apps>, then `cp .env.example .env` and fill it in. Without it, Reddit
results come from the bundled documents (January 2024).

## How it works

```
front/  Next.js      the page, rendered on the server
back/   FastAPI      search API + background ingestion
db      PostgreSQL + pgvector
```

- **Ingestion** (`back/app/ingest.py`) runs in the background and refreshes every subject once a day
  (`REFRESH_HOURS`), so a search never waits for Reddit or arXiv. Only new or modified documents are
  embedded. When arXiv throttles the client it backs off, and a
  source that keeps failing is retried after 15 minutes.
- **Embeddings** are computed locally on the CPU with `all-MiniLM-L6-v2` (384 dimensions), which is
  included in the image. No API key. The model is trained on English, like the corpus.
- **Search** (`back/app/search.py`) embeds the query and orders documents by cosine distance over an
  HNSW index. Similar content is the nearest neighbours of each result.

API docs: <http://localhost:8000/docs>. To start from scratch: `docker compose down -v`.

## Development

```bash
# Database, with an extra one for the tests
docker run -d --name search-dev -p 5432:5432 -e POSTGRES_USER=search -e POSTGRES_PASSWORD=search \
  -e POSTGRES_DB=search_test pgvector/pgvector:pg17

# Back: tests use a fake embedder, so they do not need the model
cd back && pip install -r requirements-dev.txt && ruff check . && pytest

# Front: expects the API on http://localhost:8000 (override with API_URL)
docker compose up -d back
cd front && npm install && npm run dev
```

Subjects are defined in `back/app/models.py`.
