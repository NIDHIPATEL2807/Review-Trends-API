# CanvasOTT — Backend Assignment

A backend service built with **FastAPI**, **Celery**, **SQLAlchemy + Alembic**, and **Redis** that manages reviews with edit history, categories, and async access logging.

> 🎬 **Demo video:** [Watch on YouTube](https://youtu.be/-KuXdM2GKac)

---

## What is this?

A REST API that tracks versioned reviews (each review can have multiple history entries), groups them by category, enriches them with AI-generated tone and sentiment when missing, and logs all access asynchronously via Celery.

---

## Why we're building it

This is a backend assignment submission. The goal is to demonstrate:

- Proper relational database design with versioned records (ReviewHistory pattern)
- Efficient SQL queries — specifically aggregating on the **latest** version of each review, not all versions
- Cursor-based pagination (not offset, which breaks on live data)
- Asynchronous task processing with Celery + Redis, completely decoupled from the HTTP response
- LLM integration (Groq, with Gemini as an alternative) for enriching review data with tone and sentiment on-demand

---

## Database Schema

### `ReviewHistory`
Stores every version of a review. Same `review_id` = same review, different versions identified by `created_at`.

| Field | Type | Notes |
|-------|------|-------|
| id | bigint PK | auto increment |
| text | varchar | nullable |
| stars | int | 1–10 |
| review_id | varchar(255) | not unique — same review, multiple versions |
| tone | varchar(255) | nullable — filled by LLM if missing |
| sentiment | varchar(255) | nullable — filled by LLM if missing |
| category_id | FK → Category | many-to-one |
| created_at | datetime | |
| updated_at | datetime | |

### `Category`
| Field | Type |
|-------|------|
| id | bigint PK |
| name | varchar(255) unique |
| description | text |

### `AccessLog`
| Field | Type |
|-------|------|
| id | bigint PK |
| text | varchar |

---

## API Endpoints

### `GET /reviews/trends`
Returns top 5 categories ranked by **average stars**, calculated only on the **latest version** of each review.

Response fields per category: `id`, `name`, `description`, `average_stars`, `total_reviews`

Logs `"GET /reviews/trends"` to `AccessLog` async via Celery — response does not wait.

---

### `GET /reviews/?category_id=<id>`
Returns all reviews for a category, **cursor paginated** (page size 15), sorted by `created_at` of the latest version descending.

Response fields per review: `id`, `text`, `stars`, `review_id`, `created_at`, `tone`, `sentiment`, `category_id`

If `tone` or `sentiment` is null, calls the **Groq API** (Gemini optional) to infer them from the review text and stars before returning, and persists the result.

Logs `"GET /reviews/?category_id=<category_id>"` to `AccessLog` async via Celery — response does not wait.

---

## Stack

| Layer | Technology |
|-------|-----------|
| Server | FastAPI |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| Async tasks | Celery |
| Task broker & backend | Redis |
| LLM enrichment | Groq (default) / Gemini |
| Database | PostgreSQL |

---

## Project Layout

```
app/
  main.py            FastAPI app + /health
  config.py          Settings from .env
  database.py        Engine, session, Base
  models.py          Category, ReviewHistory, AccessLog
  schemas.py         Pydantic response models
  crud.py            Latest-version logic, trends, cursor pagination
  llm.py             Groq/Gemini tone+sentiment (heuristic fallback)
  celery_app.py      Celery wired to Redis
  tasks.py           Async access-log task
  routers/reviews.py The two endpoints
alembic/             Migrations (0001 initial)
seed.py              Sample data generator
tests/               pytest suite for the tricky rules
```

---

## Getting Started

> You run every command yourself. Nothing here is auto-executed.
> Commands shown for **Windows PowerShell** (your shell). All Python runs inside a **venv**.

### 1. Start Postgres + Redis (local install — primary path)
Make sure you have **PostgreSQL** and **Redis** installed and running locally, then
create the database:
```powershell
# once, in psql (or pgAdmin):  CREATE DATABASE canvasott;
```
Point `DATABASE_URL` / `REDIS_URL` in your `.env` at your local instances
(defaults assume `localhost:5432` and `localhost:6379`).

### 2. Create and activate a virtual environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
> If activation is blocked, run once:
> `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`

### 3. Install dependencies
```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure environment
Your `.env` already exists. Make sure it has `DATABASE_URL`, `REDIS_URL`,
`CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, and a `GROQ_API_KEY`.
See [.env.example](.env.example) for the full list.

### 5. Run migrations
```powershell
alembic upgrade head
```

### 6. Seed sample data (optional but recommended)
```powershell
python seed.py
```
This is **reproducible** (fixed random seed) and resets the tables with
`TRUNCATE ... RESTART IDENTITY`, so category ids always start at 1. It also plants
deliberate edge cases in category 1 (`rev-flip`, `rev-tie`, `rev-min`, `rev-max`,
`rev-unicode`) and leaves one category ("Live Events") empty on purpose.

### 7. Start the Celery worker (new terminal, venv activated)
```powershell
celery -A app.celery_app worker --loglevel=info --pool=solo
```
> `--pool=solo` is used on Windows (the default prefork pool doesn't work there).
> On macOS/Linux you can drop `--pool=solo`.

### 8. Start the API (another terminal, venv activated)
```powershell
uvicorn app.main:app --reload
```

Open the interactive docs at **http://localhost:8000/docs**.

---

## Trying the Endpoints

The easiest way to explore is the **interactive Swagger UI** — open it in your
browser once the API is running:

```
http://localhost:8000/docs
```

It lists both endpoints, lets you fill in parameters, and shows the full response —
no curl needed.

### Sample curl commands (run these directly)

```powershell
# 1. Top 5 categories by average stars
curl http://localhost:8000/reviews/trends
```

```powershell
# 2. Reviews for category 1 — page 1 (returns 15 items + a next_cursor)
curl "http://localhost:8000/reviews/?category_id=1"
```

```powershell
# 3. Unknown category — returns 404
curl "http://localhost:8000/reviews/?category_id=9999"
```

**Page 2 (cursor pagination):**
Copy the `next_cursor` value from command 2's response, then paste it below:
```powershell
# Replace <PASTE_CURSOR_HERE> with the next_cursor from command 2
curl "http://localhost:8000/reviews/?category_id=1&cursor=<PASTE_CURSOR_HERE>"
```
> In Swagger UI (`/docs`), go to `GET /reviews/` → click **Try it out** →
> fill in `category_id=1` and paste the cursor into the `cursor` field.

To confirm async logging: after any request, the Celery worker terminal prints
`Task app.tasks.log_access ... succeeded` — that happens *after* the HTTP
response is already returned, proving the log is written out of band.

### Example response — `GET /reviews/trends`
```json
[
  {"id": 6, "name": "Downloads", "description": "Offline viewing experience",
   "average_stars": 6.0, "total_reviews": 5},
  {"id": 3, "name": "User Interface", "description": "App navigation and discovery experience",
   "average_stars": 5.6, "total_reviews": 5}
]
```

### Example response — `GET /reviews/?category_id=1`
```json
{
  "items": [
    {"id": 28, "text": "Buffering constantly even on fast wifi, frustrating.",
     "stars": 4, "review_id": "rev-0015", "created_at": "2026-01-16T18:00:00",
     "tone": "frustrated", "sentiment": "negative", "category_id": 1}
  ],
  "next_cursor": "MjAyNi0wMS0wN1QxODowMDowMHwxMA=="
}
```
Pass `next_cursor` back as `?cursor=...` to fetch the next page; it's `null` on the last page.

---

## Troubleshooting

- **Celery can't connect to Redis / "connection refused"** — make sure Redis is
  actually running and listening on `localhost:6379`.
- **Running Redis via WSL on Windows:** WSL shuts its VM down shortly after it goes
  idle, which kills Redis mid-session. Keep one terminal open running
  `wsl -d Ubuntu -- sleep infinity` to pin the VM alive while you work.
- **Postgres auth error on `alembic upgrade head`** — the password in `DATABASE_URL`
  doesn't match your Postgres user. Fix it in `.env`.

---

## Running the Tests

The project ships with a `pytest` suite that proves the tricky rules. Tests run
against an in-memory SQLite database and stub out Redis and the LLM, so **you do
not need Postgres, Redis, or an API key to run them** — they're fast and offline.

```powershell
# venv activated
pip install -r requirements.txt   # if you haven't already (pytest is included)
pytest
```

What's covered:

| Test | Proves |
|------|--------|
| `test_latest_version_wins` | Only the newest version of a `review_id` is used |
| `test_tie_breaker_same_created_at` | Equal `created_at` → larger `id` (newer) wins |
| `test_latest_version_category_move` | A moved review leaves its old category |
| `test_trends_orders_by_avg_desc_top5_and_excludes_empty` | Top 5 by avg stars; empty categories excluded |
| `test_total_reviews_counts_distinct_not_history_rows` | `total_reviews` counts reviews, not edits |
| `test_pagination_page_size_and_cursor` | 15/page, keyset cursor, `null` on last page, no overlap |
| `test_cursor_roundtrip_and_invalid` | Cursor encodes/decodes; garbage is rejected |
| `test_stars_check_constraint` | The DB rejects stars outside 1–10 |
| `test_*` (API) | Endpoint shapes, `400` on bad cursor, LLM fills nulls & persists, existing moods not overwritten |

---

## How the Requirements Map to the Code

| Requirement | Where |
|-------------|-------|
| Schema (3 tables, exact fields) | [app/models.py](app/models.py) |
| Latest version per `review_id` | `_latest_versions_subquery` in [app/crud.py](app/crud.py) |
| Trends: top 5 by avg stars | `get_trends` in [app/crud.py](app/crud.py) |
| Cursor pagination, page size 15 | `get_reviews_by_category` in [app/crud.py](app/crud.py) |
| LLM tone/sentiment when null | [app/llm.py](app/llm.py) + router |
| Async access log (Celery+Redis) | [app/tasks.py](app/tasks.py), `.delay()` in router |
| FastAPI / SQLAlchemy / Alembic | throughout + [alembic/](alembic/) |
| Tests for the tricky rules | [tests/](tests/) |

---

## Key Design Decisions

- **"Latest version per `review_id`"** is computed with a window function
  (`ROW_NUMBER() OVER (PARTITION BY review_id ORDER BY created_at DESC, id DESC)`),
  so every aggregation and listing only ever considers the newest edit of each review.
- **Cursor pagination is keyset-based** — the cursor encodes the last row's
  `(created_at, id)` and the next page seeks past it. This stays correct even if
  rows are inserted while paginating (unlike offset pagination).
- **Access logging is fully decoupled** — the endpoint calls `log_access.delay(...)`
  and returns immediately; the Celery worker writes the row out of band.
- **LLM enrichment is computed on demand and persisted** — when a review's tone or
  sentiment is null, it's inferred via Groq and written back, so it's only ever
  computed once. If no API key is configured, a deterministic stars-based heuristic
  is used so the app always runs.
- **`total_reviews`** counts distinct logical reviews (latest versions), not raw
  history rows.
