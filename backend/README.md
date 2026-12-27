# PromptGuard backend

Run these commands from `backend/` with Python 3.12+ and uv.

```powershell
uv sync
uv run uvicorn promptguard.api:app --host 127.0.0.1 --port 8000
```

Open [the local API explorer](http://127.0.0.1:8000/docs). The server has no authentication. Keep it on loopback.

The API automatically migrates `~/.promptguard/promptguard.db` and seeds three comparison snapshots with six runs. Set `DATABASE_URL` to a SQLite file URL or a PostgreSQL URL to use a different database. PostgreSQL requires an existing database with permission to create tables. Both engines use the same Alembic revisions.

`promptguard gate` writes completed comparisons to the same database, including failing gates. `promptguard run` evaluates one recording without saving a pair. All replays use the packaged recordings without model keys.

## Stage 3 requests

| Method and path | Result |
| --- | --- |
| GET `/health` | Database connectivity check |
| GET `/api/suites` | Snapshot history, newest first, with both run summaries |
| GET `/api/suites/{suite_id}` | One snapshot by UUID |
| GET `/api/runs` | Run summaries and roles, optionally filtered by `suite_id` |
| GET `/api/runs/{run_id}` | Run with case scores, attempt checks, redacted locations and rubric status |
| GET `/api/runs/{run_id}/diff?baseline_id={baseline_id}` | Stored candidate compared with a compatible baseline, using the V1 decision rules |
| POST `/api/runs/replay` | 201 with the new candidate Run, a Location header and a Link to its diff |

Lists return `items` and `total`. Use `limit` (1–100, default 20) and `offset` (default 0). IDs are lowercase hyphenated UUIDs. Replay accepts an uncompressed JSON object of at most 1 KiB with exactly `suite_id` and `version`. Select `v1` for a passing control or `v2` for the recorded regression. Each request saves a fresh snapshot and both roles atomically. Only bundled suite revisions can be replayed.

```powershell
$api = 'http://127.0.0.1:8000/api'
$suite = (Invoke-RestMethod "$api/suites").items | Where-Object slug -eq 'flaky' | Select-Object -First 1
$body = @{ suite_id = $suite.suite_id; version = 'v2' } | ConvertTo-Json
$run = Invoke-RestMethod "$api/runs/replay" -Method Post -ContentType application/json -Body $body
Invoke-RestMethod "$api/runs/$($run.summary.run_id)/diff?baseline_id=$($suite.baseline.run_id)"
```

A regression is a successful HTTP operation with `gate` set to `fail`. Errors contain `error.code`, `error.message` and a nullable `error.path`. Invalid requests or incompatible comparisons return 400, missing IDs or wrong roles 404, oversized bodies 413, unsupported media 415 and storage failures 500.

## Verification

Run `uv run ruff check .`, `uv run mypy .` and `uv run pytest`. API and storage tests use fresh SQLite files by default. To exercise PostgreSQL, set `PROMPTGUARD_TEST_POSTGRES` to a dedicated test database URL. The tests create and drop a unique schema per test. CLI subprocess tests always use temporary SQLite files.
