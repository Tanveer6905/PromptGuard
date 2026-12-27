# PromptGuard engineering rules

These rules apply to the entire repository. Stage 1 contains only this file, the [V1 specification](docs/01-spec.md) and the [architecture contract](docs/02-architecture.md). The tree in the architecture document is a plan for subsequent stages.

## Boundaries

- `backend/` uses Python 3.12, FastAPI, Pydantic v2 and Typer. HTTP and CLI call the same evaluation service. Keep validation, grading, aggregation and diff logic independent of transport, provider SDKs and the database.
- Use SQLite by default and PostgreSQL via `DATABASE_URL`. Keep one schema and one set of migrations. Commit a complete comparison atomically.
- `frontend/` uses React, TypeScript and Vite. Render the API's scores, findings and gate decision. Never regrade or decide CI status in the browser.

## Invariants

1. **Replay works offline on first use.** Bundle all three suites and realistic, sanitized baseline and candidate recordings in the installed package. Require no key, network, live SDK, Docker, external database or working-directory convention. Never generate random responses, execute recorded tools, time local playback as model latency or fall back to live calls.
2. **Tier 1 always runs first.** Run every configured deterministic check per attempt, including JSON Schema, exact ordered tool names and arguments, forbidden and PII patterns, latency and total tokens. Keep all failures. Any failure ends grading for that attempt. Mark Tier 2 skipped and never invoke a semantic or rubric judge for it.
3. **Keep decisions reproducible.** Match by case ID and attempt index, require complete inputs and use the exact integer `pass@k` calculation and gate in the spec. No resampling, floating-point thresholds or offsetting one case's regression with another's improvement. Record judge outcomes for offline replay.
4. **Preserve the CLI contract.** Exit `0` for pass, `1` for a completed regression or policy failure, `2` for malformed suite, configuration or input. Execution errors also exit `2` with a distinct diagnostic. Keep machine output separate from diagnostics.
5. **Keep the trust boundary small.** No authentication boilerplate. Bind locally by default. No credentials in code, fixtures, logs or reports. Use only inert test markers. Treat traces and suites as untrusted data. Enforce the architecture's byte, count and nesting limits in both entry points before grading. Never run uploaded code, resolve external schema references or echo sensitive values.

## Verification for implementation stages

Run the following gates from the indicated directories as soon as the corresponding component exists. All applicable gates must pass before merge. Report commands and outcomes, including any skipped gate and why.

| Directory | Required commands | Required coverage |
| --- | --- | --- |
| `backend/` | `pytest`, `ruff check`, `mypy` | Run tests with SQLite and PostgreSQL. Cover all seed outcomes offline with keys unset, zero judge calls after Tier 1 failures, exact score boundaries, exit codes, invalid and oversized inputs, redaction and rollback. |
| `frontend/` | `npm run typecheck`, `npm run build`, `npx playwright test` | Playwright E2E against the real replay API must cover seed comparison, case drill-down, skipped checks, stability, masked evidence, successful control and rejected upload. |

When changing a contract, update both its documentation and its acceptance tests in the same change. Never weaken a fixture expectation to make a failing gate green.
