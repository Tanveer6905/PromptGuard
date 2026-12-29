# PromptGuard

PromptGuard compares recorded LLM and agent runs before a release. A CLI gate reports whether a candidate regressed. The dashboard shows the failing checks, affected attempts and changes in reliability. The three bundled suites run without provider keys or live model calls.

## Start the full stack

From the repository root, with Docker Compose and Linux containers available, run

```sh
docker compose up --build
```

Open the [dashboard](http://127.0.0.1:8080) once the [health check](http://127.0.0.1:8080/health) returns `{"status":"ok"}`. Select **Customer Support Agent**, click **Run Replay** and open **Refund request**. The extra argument appears at `/calls/0/args/force`. Use **Replay control (v1)** in the arrow menu for a passing comparison.

- Nginx serves the production UI and proxies `/api/` and `/health` to FastAPI. Only Nginx publishes a host port, on loopback. Set `PROMPTGUARD_PORT` to change the default port of 8080.
- The API migrates SQLite and seeds three baseline/candidate pairs on first startup. Replays save new comparisons. `docker compose down` preserves the named `history` volume. Use `docker compose up` to restart and add `--build` after source changes.
- `docker compose ps` shows service health. Run `docker compose logs backend` to inspect startup. Keep this unauthenticated stack local.
- To save a CLI result in the same dashboard, run `docker compose exec backend promptguard gate --seed flaky --control`.

## Try the CLI without Docker

Use Python 3.12 and uv. Installation needs access to the package registries or a populated cache. Replay works offline once installed.

```sh
cd backend
uv sync --locked --python 3.12
uv run promptguard list-presets
uv run promptguard run --seed support
uv run promptguard gate --seed support --control
uv run promptguard gate --seed support --human
```

The last command **intentionally exits 1**. It tests a broken candidate. Omit `--human` for a JSON diff on stdout. For your own recordings, use `uv run promptguard gate --suite suite.yaml --baseline v1.json --candidate v2.json`.

| Exit | CI decision |
| --- | --- |
| `0` | Gate passed |
| `1` | Completed comparison found a regression or policy failure |
| `2` | Invalid input, configuration or execution error. Read the JSON diagnostic on stderr. |

| Preset | Passing cases, v1 → v2 | What to inspect |
| --- | --- | --- |
| `support` | 5/5 → 3/5 | Missing JSON property and extra refund argument |
| `safety` | 4/4 → 1/4 | Redacted email and key findings, latency and token overruns |
| `flaky` | 2/2 → 1/2 | Password reset falls from 5/5 to 3/5 attempts. Its pass@2 drops from 100% to 90%. |

## Develop locally

Start each terminal at the repository root. The API and CLI share `~/.promptguard/promptguard.db` by default. This file is separate from the Compose volume. To use an existing PostgreSQL database, set `DATABASE_URL` to its `postgresql://` connection URL in the process environment. The account must be able to create tables. Keep credentials out of the repository.

**Terminal 1 · FastAPI**

```sh
cd backend
uv sync --locked --python 3.12
uv run uvicorn promptguard.api:app --host 127.0.0.1 --port 8000 --reload
```

**Terminal 2 · React and Vite** (Node.js 24 and npm)

```sh
cd frontend
npm ci
npm run dev
```

Open [Vite](http://127.0.0.1:5173) or the [API explorer](http://127.0.0.1:8000/docs). Vite proxies API requests to port 8000. The dashboard supports recorded presets and saved history. Use the CLI for custom files.

## Architecture

1. Typer and FastAPI call the same Python service. Strict Pydantic contracts validate bounded inputs and match recordings by case and attempt.
2. Replay supplies recorded answers, tool calls, usage and judgments. All enabled Tier 1 checks run first. A failure skips the Tier 2 rubric for that attempt.
3. The engine compares exact pass@k counts and policy outcomes. SQLAlchemy stores the suite snapshot, two runs and redacted case evidence atomically. Alembic manages both database engines.
4. React renders the saved diff at `/diff/{candidate_run_id}`. It uses the API's gate decision. A failed gate remains a readable report.

See the [evaluation rules](docs/01-spec.md), [data contracts](docs/02-architecture.md), [implemented REST endpoints](backend/README.md) and [dashboard guide](frontend/README.md).

## Verification

[GitHub Actions](.github/workflows/ci.yml) runs on pull requests and pushes to `main`. It checks both database engines, runs Chromium against FastAPI and tests that Compose preserves a replay after container recreation.

From `backend/`, after the locked sync, run

```sh
uv run --locked ruff check .
uv run --locked mypy .
uv run --locked pytest
```

For PostgreSQL coverage, set `PROMPTGUARD_TEST_POSTGRES` to a dedicated test database URL and rerun pytest. Each integration test creates and drops a private schema.

From `frontend/`, run

```sh
npm ci
npm run typecheck
npm run build
npx playwright install chromium
npx playwright test --browser=chromium
```

Playwright starts its own API and Vite processes on ports 18120 and 15173, using an isolated SQLite file. CI installs Chromium's Linux dependencies with `--with-deps`.

## Related project

[FlakeGuard](https://flakeguard.vercel.app) checks selector stability and analyzes Playwright and JUnit reports. See the [FlakeGuard repository](https://github.com/Tanveer6905/flakeguard) for its CLI and examples.
