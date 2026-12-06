# lyrfold-api

FastAPI backend for Lyrfold. Rules: [`AGENTS.md`](AGENTS.md). Product and API: [`../LYRFOLD_PROJECT_SPEC.md`](../LYRFOLD_PROJECT_SPEC.md).

## Run it

Everything in Docker (API, worker, PostgreSQL and Redis; reads your `.env`, applies migrations on start):

```bash
docker compose up -d --build     # rebuild after changing code
docker compose logs -f api worker
docker compose down              # stop (data stays in volumes)
```

Do not run the API from `uv` at the same time: both want port 8000.

Or run only the database and Redis in Docker and the API with `uv` (hot reload):

```bash
docker compose up -d db redis    # PostgreSQL 18 (lyrfold, lyrfold_test) and Redis 8
uv sync
uv run alembic upgrade head
uv run uvicorn src.main:app --reload
# in another terminal: the worker that reads the pages (-P solo on Windows)
uv run celery -A src.celery_app worker -P solo -l INFO
```

Docs at `http://localhost:8000/docs` (only when `ENVIRONMENT` is `local` or `staging`).

## Settings (environment variables or a local `.env`, never committed)

| Variable | Default | Notes |
|---|---|---|
| `ENVIRONMENT` | `local` | `local`/`staging` expose `/docs`. |
| `DATABASE_URL` | `postgresql+asyncpg://lyrfold:lyrfold@localhost:5433/lyrfold` | Async driver required. |
| `CORS_ORIGINS` | `[]` | JSON list. For the Angular dev server: `["http://localhost:4200","http://localhost:4301"]`. |
| `REDIS_URL` | `redis://localhost:6380/0` | Celery broker (host port 6380: 6379 is often taken). |
| `STORAGE_BACKEND` | `local` | `local` (disk, `var/storage`) or `s3` (set `STORAGE_S3_*`; not exercised yet). |
| `TRANSCRIPTION_PROVIDER` | `gemini` | `gemini` (default), `claude`, or `demo` (does not read images, needs no key). |
| `TRANSCRIPTION_CLAUDE_API_KEY` / `TRANSCRIPTION_CLAUDE_MODEL` | none / `claude-haiku-5-5` | Needed when the provider is `claude`. |
| `TRANSCRIPTION_GEMINI_API_KEY` / `TRANSCRIPTION_GEMINI_MODEL` | none / `gemini-3.5-flash` | Needed when the provider is `gemini`. Check the model id against `models.list`. |
| `TRANSCRIPTION_GEMINI_THINKING_LEVEL` | `medium` | `minimal`, `low`, `medium` or `high`. Measured on real pages: `low` was fast but misread; `medium` is the balance. |
| `TRANSCRIPTION_TIMEOUT_SECONDS` | `180` | Wait for the provider's answer to one page. |
| `TEST_DATABASE_URL` | `.../lyrfold_test` | Tests wipe this database. |

## Checks

```bash
uv run ruff check src tests alembic && uv run ruff format --check src tests alembic
uv run pytest        # needs the db container: tests use a real PostgreSQL on purpose
```

## Layout

One package per domain under `src/`: `poems/`, `manuscripts/`, `transcription/`, `exports/`, `storage/`.

Exports (DOCX with python-docx, PDF with reportlab, pictures prepared with Pillow) are built by the same Celery worker. The PDF uses the standard Times font, so it covers Western European languages only.

With the API on port 8000 and the worker running, `npm run start:api` in `lyrfold-web-app/` serves the app against the real backend through a dev proxy (`proxy.conf.json`).

## Choosing the transcription provider

Gemini was chosen after comparing both on real manuscripts (Claude Haiku 5.5 produced invented words). Both providers are called over REST with `httpx`; the worker sends each page turned and cropped as the author arranged it, as a JPEG of at most 2000 px. To compare them on your own manuscripts (real, billed requests; set both keys first):

```
uv run python -m scripts.compare_providers page1.jpg page2.jpg
```

The default provider is Gemini, so set `TRANSCRIPTION_GEMINI_API_KEY` (or `TRANSCRIPTION_PROVIDER=demo` to work without a key). A job whose provider has no key fails with `PROVIDER_NOT_CONFIGURED`. The adapters were tested against simulated responses only: run the script once with real keys before relying on them.
