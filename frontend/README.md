# PromptGuard dashboard

Start FastAPI in one terminal from the repository root.

```powershell
cd backend
uv run uvicorn promptguard.api:app --host 127.0.0.1 --port 8000
```

Start Vite in a second terminal.

```powershell
cd frontend
npm ci
npm run dev
```

Open [the dashboard](http://127.0.0.1:5173). Vite proxies `/api` and `/health` to the local server. Set `PROMPTGUARD_API` before starting Vite to use another backend origin. The font and icons ship with the frontend.

## Comparing runs

- Choose a suite and a saved candidate. The paired baseline is selected automatically. Select a different baseline from the same suite revision to compare across runs.
- **Run Replay** saves a v2 replay against v1. The arrow menu also offers a v1 control. Each creates a new pair. Run history reopens saved comparisons without running the grader again.
- The URL `/diff/{candidate_run_id}` identifies the saved comparison in the current database. A baseline override adds `?baseline_id={baseline_run_id}`.
- Select a case for paired attempts. The drawer starts at the first failed candidate attempt. **Copy JSON** copies the redacted case diff. **Export JSON** downloads the complete API report.

Gate status, pass/fail outcomes and regression reasons come from FastAPI. Reliability is the arithmetic mean of the per-case pass@k ratios, with change in percentage points. Latency and total tokens are averages across attempts. A budget breach reflects a failed check on an individual attempt. No budget is inferred when a check is absent.

## Verification

```powershell
npm run typecheck
npm run build
npx playwright install chromium
npm run test:e2e
```

Playwright starts FastAPI on port 18120 with a dedicated SQLite file under `.e2e/` and Vite on port 15173. It leaves the normal database untouched. The Stage 3 API accepts replay JSON and rejects multipart file submissions. The tests verify that rejection and check that no comparison was created.
