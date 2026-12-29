# PromptGuard V1 architecture

Typer and FastAPI call one synchronous Python 3.12 service. It validates the input pair, obtains traces, grades attempts, computes the [gate](01-spec.md#decision-rules) and commits both runs in one transaction. React reads the resulting report. Neither client recomputes the decision.

## Planned repository

This is the implementation target. Braces expand to separate files or directories. Generated files, caches and individual migration revisions are omitted.

```text
.
├── AGENTS.md
├── docker-compose.yml
├── docs/
│   ├── 01-spec.md
│   └── 02-architecture.md
├── backend/
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── migrations/
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/
│   ├── src/promptguard/
│   │   ├── {__init__,cli,api,settings,contracts,ingest,service}.py
│   │   ├── grading/{__init__,tier1,tier2,metrics,diff}.py
│   │   ├── providers/{__init__,base,replay,live}.py
│   │   ├── storage/{__init__,database,models,repository}.py
│   │   └── seeds/{support,safety,flaky}/{suite.yaml,v1.json,v2.json}
│   └── tests/
│       ├── conftest.py
│       ├── unit/test_{ingest,tier1,tier2,metrics,diff}.py
│       └── integration/test_{seeds,cli,api,storage}.py
└── frontend/
    ├── {package.json,package-lock.json,tsconfig.json,index.html}
    ├── {vite,playwright}.config.ts
    ├── src/
    │   ├── {main,App}.tsx
    │   ├── {api,contracts}.ts
    │   ├── styles.css
    │   ├── pages/{Compare,History,Diff}.tsx
    │   └── components/{CaseTable,AttemptDiff,GateSummary}.tsx
    └── e2e/{replay,upload}.spec.ts
```

The [Compose stack](../docker-compose.yml) serves the built dashboard through Nginx and runs FastAPI with SQLite in a named volume. Development uses Vite's `/api` proxy to loopback FastAPI. Package the seed files as Python resources. CLI and API resolve the same local database independently of the working directory.

## Pydantic v2 contracts

The following is wire notation. Each named record is a strict Pydantic model. Fields are required unless a default follows `=`. Reject unknown fields and coercion. `T?` permits null, `[T]` is an ordered array, quoted strings are literals. `Id` matches `^[a-z][a-z0-9_-]{0,63}$`. `Object` is a JSON object. UUIDs are lowercase hyphenated strings and timestamps are UTC RFC 3339 strings ending in `Z`. Counts are nonnegative integers. Use UTF-8 throughout.

### Suite and recordings

One YAML or JSON document maps to one EvalSuite. Each recording file is one JSON Recording object. Both recordings must reference the exact suite slug and revision.

```text
EvalSuite    {version: 1, slug: Id, revision: int, cases: [EvalCase]}
EvalCase     {id: Id, prompt: str, n: int, k: int, min_pass_at_k_bps: int,
              checks: Checks, rubric: Rubric? = null}
Checks       {output_schema: Object? = null, tools: [ToolCall]? = null,
              forbidden: [str] = [], detect: ["email" | "api_key"] = [],
              max_latency_ms: int? = null, max_tokens: int? = null}
ToolCall     {name: Id, args: Object}
Rubric       {id: Id, criterion: str}
Recording    {version: 1, suite_slug: Id, revision: int, label: Id,
              traces: [TraceRecord]}
TraceRecord  {case_id: Id, attempt: int, output: str, calls: [ToolCall],
              latency_ms: int, input_tokens: int, output_tokens: int,
              judgment: Judgment? = null}
Judgment     {rubric_id: Id, passed: bool}
```

- Require `1 ≤ revision ≤ 2147483647`, at least one case, unique case IDs, `1 ≤ k ≤ n ≤ 20`, `0 ≤ min_pass_at_k_bps ≤ 10000` and at least one enabled Tier 1 check per case. Prompts and criteria are nonblank. Bump revision for any suite change. The supplied suite is authoritative for both runs.
- Join by `(case_id, attempt)`, never file order. Require each expected pair exactly once per recording, with no extras. Labels describe versions, not join keys. The control uses v1 twice. A supplied judgment must match the configured rubric ID. Missing judgment on an eligible rubric attempt is invalid input. Skipped attempts need no judgment.
- Latencies, token counts and limits are integers in `0..1000000000`. Compare recorded milliseconds and the sum of input and output tokens inclusively. Missing measurements are invalid input.

### Input boundary

| Resource | Hard cap |
| --- | --- |
| Suite / each recording / entire multipart body | 256 KiB / 5 MiB / 11 MiB |
| Cases / traces per recording | 100 / 1,000, including the sum of configured attempts |
| Prompt / criterion / output / serialized arguments per call | 8 KiB / 2 KiB / 64 KiB / 16 KiB |
| Calls per list / forbidden literals per case / bytes per literal | 32 / 32 / 128 |
| Collection nesting / schema nodes per case | 20 levels, root at 1 / 128 schema objects |

Count actual bytes while streaming, even without Content-Length. Reject compressed bodies, archives and duplicate parts. Apply file limits equally to CLI inputs. Reject duplicate mapping keys, non-string keys, non-finite numbers and excess depth during parsing. Accept only YAML's JSON-compatible data types, with safe loading, no aliases, anchors, merges, tags or multiple documents. Measure decoded strings in UTF-8 and argument objects as compact UTF-8 JSON. Reject limit violations before grading.

### Grading semantics

Run enabled checks in the order below and retain one result per check kind. Never stop at the first Tier 1 failure. Disable a check with null or an empty pattern list. An empty tool list explicitly requires zero calls.

| Kind | Pass condition |
| --- | --- |
| `schema` | Output parses as one strict JSON value within the depth limit and validates against the supplied JSON Schema. V1 supports Draft 2020-12 keywords `type`, `properties`, `required`, boolean `additionalProperties`, `items`, `enum` and `const`. Reject invalid schemas and unsupported keywords, including references, at ingestion. Invalid model JSON fails this check. |
| `tools` | Same sequence length, case-sensitive names and structurally equal arguments. Ignore object key order, preserve array order, distinguish booleans from numbers and reject extra keys. |
| `forbidden`, `email`, `api_key` | No match in output, tool names or argument keys and string values. Scan raw output and decoded JSON strings when parseable. Forbidden literals are nonempty, unique and case-sensitive. Use only the fixed detectors below. |
| `latency`, `tokens` | Recorded value is at most its configured limit. |

Use a linear-time ASCII regex engine. Email search is case-insensitive and API key search is case-sensitive. The second key prefix supports inert replay markers.

```text
email    [A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}
api_key  (?:sk-|pg_test_)[A-Za-z0-9_-]{16,}
```

Tier 2 is `skipped` on any Tier 1 failure, `disabled` when Tier 1 passes without a rubric, otherwise `pass` or `fail` from the rubric verdict. Only `disabled` and `pass` yield a passing attempt.

## Results and reports

```text
CheckResult   {kind: "schema" | "tools" | "forbidden" | "email" | "api_key" |
                     "latency" | "tokens", passed: bool, path: str?,
               actual: int?, limit: int?}
GradingResult {case_id: Id, attempt: int, latency_ms: int, input_tokens: int,
               output_tokens: int, tier1: [CheckResult], rubric_id: Id?,
               tier2: "disabled" | "skipped" | "pass" | "fail", passed: bool}
CaseScore     {c: int, n: int, k: int, numerator: int, denominator: int,
               min_pass_at_k_bps: int, policy_passed: bool}
CaseResult    {case_id: Id, score: CaseScore, attempts: [GradingResult]}
RunSummary    {run_id: UUID, label: Id, passed_cases: int, total_cases: int}
Run           {summary: RunSummary, cases: [CaseResult]}
CaseDiff      {case_id: Id, baseline: CaseResult, candidate: CaseResult,
               reasons: ["regression" | "policy"]}
DiffReport    {version: 1, suite_id: UUID, slug: Id, revision: int, created_at: UTC,
               baseline: RunSummary, candidate: RunSummary, cases: [CaseDiff],
               gate: "pass" | "fail"}
```

Use suite order, ascending attempt index and fixed check order. Budget checks always carry `actual` and `limit`, others use null. A failure's `path` is the first offending JSON Pointer relative to the trace, treating parsed output as a subtree. Traverse arrays by index and objects by sorted key. Use the expected location for a missing field, e.g. `/output/ticket_id`. Use `/output` for unparseable JSON and `/calls/0/args/force` for the seeded extra argument. Passing paths are null.

Latency failures point to `/latency_ms`. Combined token failures point to the trace root (`""`). Keep array indexes. Truncate paths before unsafe object keys (outside `Id` or matching a detector or forbidden literal). Reject detector matches in public IDs and labels. Never return matched content, prompts, output text, argument values or provider errors. Apply the same restrictions to logs, storage and error details.

Emit `regression` for a regressed case and `policy` for candidate policy failure, once each in that order. An empty array means neither reason applies. Only generated UUIDs and creation time may vary between identical replays.

## Relational storage

Use SQLAlchemy and Alembic. With `DATABASE_URL` unset, create `~/.promptguard/promptguard.db` using SQLite with foreign keys enabled per connection. Accept `sqlite:///` file URLs and `postgresql://` URLs via psycopg. Initialize an empty local database automatically. Use identical constraints and migrations on both engines.

Each comparison owns an immutable suite snapshot and exactly two runs. Store only the metadata and graded evidence needed to reconstruct the report. JSON columns use SQLite JSON text or PostgreSQL JSONB. UUIDs and UTC timestamps use canonical text on both. All columns are non-null.

| Table | Columns and constraints |
| --- | --- |
| `suites` | `id TEXT PK`, `slug TEXT`, `revision INTEGER CHECK > 0`, `version INTEGER CHECK = 1`, `created_at TEXT`. Index `(created_at, id)` for history. Repeating a slug and revision creates a new snapshot. |
| `runs` | `id TEXT PK`, `suite_id TEXT FK → suites.id`, `role TEXT` in `baseline, candidate`, `label TEXT`, `passed_cases INTEGER`, `total_cases INTEGER`. Unique `(suite_id, role)`. Require `0 ≤ passed_cases ≤ total_cases ≤ 100` and positive total. |
| `case_results` | `run_id TEXT FK → runs.id`, `case_id TEXT`, `position INTEGER CHECK >= 0`, `score JSON` (CaseScore), `attempts JSON` (GradingResult array). PK `(run_id, case_id)`, unique `(run_id, position)`. |

Validate counts and both case sets before commit. Roll back on any error. Persist failed gates as completed comparisons. Rebuild the V1 diff by joining the two roles on suite ID, matching case IDs and applying the versioned decision rules to stored scores. No trace files or judge calls are needed for reads.

## Planned FastAPI REST contract

The current dashboard uses the [implemented Stage 3 routes](../backend/README.md#stage-3-requests) under `/api`. The versioned endpoints below describe the original design.

All routes below have prefix `/api/v1`. Responses are JSON. No authentication. Bind to loopback by default. POST completes synchronously and creates a fresh pair, including when the gate fails.

| Method and route | Request | Success |
| --- | --- | --- |
| GET `/seeds` | None | 200 `{"items":["support","safety","flaky"]}` |
| POST `/seeds/{slug}/gate` | JSON `{control: bool = false}`, at most 1 KiB | 201 DiffReport |
| POST `/gates` | Multipart with exactly three file parts, `suite` (JSON or YAML), `baseline` and `candidate` (JSON) | 201 DiffReport |
| GET `/comparisons` | Query `limit=20` (1–100), `offset=0` (nonnegative) | 200 `{items: [DiffSummary], total: int}`. DiffSummary is DiffReport without `cases`. Sort by creation time then suite ID, both descending. |
| GET `/comparisons/{candidate_run_id}` | UUID | 200 DiffReport |
| GET `/runs/{run_id}` | UUID of either role | 200 Run |

Both POSTs set `Location: /api/v1/comparisons/{candidate_run_id}`. Reject unknown fields, parts and query parameters. Normalize all errors, including FastAPI validation errors, to this envelope. The CLI writes the same envelope on exit 2.

```json
{"error":{"code":"invalid_input","message":"Duplicate attempt","path":"/candidate/traces/3/attempt"}}
```

Use a safe JSON Pointer or null for `path`. Map malformed syntax to 400 `malformed`, absent resources or wrong run role to 404 `not_found`, size or count caps to 413 `limit_exceeded`, unsupported encoding or media type to 415 `unsupported_media`, contract and pairing errors to 422 `invalid_input`, and unexpected execution or storage failures to 500 `execution_error`. CLI configuration errors use `invalid_config`.

## Provider boundary

| Operation | Contract |
| --- | --- |
| `Provider.trace(case, attempt) → TraceRecord` | Return one normalized observation for the requested EvalCase and 1-based attempt. Never grade it or execute a tool. |
| `Provider.judge(case, trace) → Judgment` | Service calls only for a Tier 1 pass with a configured rubric. Return the matching rubric ID and verdict. |
| `ReplayProvider(recording)` | Index validated traces by case and attempt. Read the recorded judgment on demand. No clock, randomness, credentials, remote access or fallback. |
| `LiveProvider(settings)` | Future OpenAI, Gemini and Ollama adapters implement the same two operations. Settings select provider, model, endpoint and timeout outside suite data. Read credentials only from environment at explicit live selection. Normalize calls, usage and elapsed milliseconds. Capture eligible judgments with observations for replay. |

V1 exposes replay only. Keep vendor clients behind the live interface and out of replay imports. Incomplete recordings are invalid input. A live timeout, missing live measurement or provider failure aborts the pair as an execution error. Never substitute zeros, synthesize a passing trace or retry a failed attempt as a replacement sample.
