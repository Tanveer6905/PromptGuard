"""PromptGuard's local, synchronous replay API."""

from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import AfterValidator, ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, aliased
from starlette.exceptions import HTTPException

from .contracts import DiffReport, Id, Record, Run, RunSummary
from .grading.diff import IncompatibleRuns
from .ingest import PRESETS, InputError, strict_json
from .storage import models, repository
from .storage.database import database_engine
from .storage.replay import initialize, replay


def _canonical(value: str) -> str:
    if str(UUID(value)) != value:
        raise ValueError("Expected a canonical UUID")
    return value


Identifier = Annotated[str, AfterValidator(_canonical)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=2147483647)]


class ReplayRequest(Record):
    suite_id: Identifier
    version: Literal["v1", "v2"]


class SuiteInfo(Record):
    suite_id: UUID
    slug: Id
    revision: int
    version: int
    created_at: datetime
    baseline: RunSummary
    candidate: RunSummary


class RunInfo(RunSummary):
    suite_id: UUID
    slug: Id
    revision: int
    created_at: datetime
    role: Literal["baseline", "candidate"]


class Page[T](Record):
    items: list[T]
    total: int


class Problem(Exception):
    def __init__(self, status: int, code: str, message: str, path: str | None = None):
        self.status = status
        self.content = {"error": {"code": code, "message": message, "path": path}}


class ErrorDetail(Record):
    code: str
    message: str
    path: str | None


class ErrorResponse(Record):
    error: ErrorDetail


def missing() -> Problem:
    return Problem(404, "not_found", "Resource not found")


def query(*allowed: str) -> Callable[[Request], None]:
    def validate(request: Request) -> None:
        params = request.query_params
        if set(params).difference(allowed) or len(params.multi_items()) != len(params):
            raise Problem(400, "invalid_input", "Unexpected or duplicate query parameter")

    return validate


async def replay_request(request: Request) -> ReplayRequest:
    if (
        request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json"
        or request.headers.get("content-encoding", "identity").lower() != "identity"
    ):
        raise Problem(415, "unsupported_media", "Expected uncompressed JSON")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 1024:
            raise Problem(413, "limit_exceeded", "Replay body exceeds 1024 bytes")
        data.extend(chunk)
    try:
        return ReplayRequest.model_validate(strict_json(data.decode("utf-8")))
    except ValidationError as exc:
        loc = exc.errors(include_input=False, include_context=False)[0]["loc"]
        path = f"/{loc[0]}" if loc and loc[0] in ReplayRequest.model_fields else None
        raise Problem(
            400, "invalid_input", "Expected suite_id and version v1 or v2", path
        ) from None
    except InputError as exc:
        if exc.code == "limit_exceeded":
            raise Problem(413, exc.code, "Nesting limit exceeded") from None
        raise Problem(400, "malformed", "Malformed JSON") from None
    except ValueError:
        raise Problem(400, "malformed", "Malformed JSON") from None


def session_for(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


Database = Annotated[Session, Depends(session_for)]
router = APIRouter(
    prefix="/api",
    responses={
        "4XX": {"model": ErrorResponse, "description": "Invalid request or missing resource"},
        500: {"model": ErrorResponse, "description": "Execution or storage failure"},
    },
)


def _suite(session: Session, suite_id: str) -> models.Suite:
    row = session.get(models.Suite, suite_id)
    if row is None:
        raise missing()
    return row


def _run(session: Session, run_id: str) -> models.Run:
    row = session.get(models.Run, run_id)
    if row is None:
        raise missing()
    return row


def _suites(
    session: Session, limit: int, offset: int, suite_id: str | None = None
) -> list[SuiteInfo]:
    baseline = aliased(models.Run)
    candidate = aliased(models.Run)
    statement = (
        select(models.Suite, baseline, candidate)
        .join(baseline, baseline.suite_id == models.Suite.id)
        .join(candidate, candidate.suite_id == models.Suite.id)
        .where(baseline.role == "baseline", candidate.role == "candidate")
        .order_by(models.Suite.created_at.desc(), models.Suite.id.desc())
    )
    if suite_id is not None:
        statement = statement.where(models.Suite.id == suite_id)
    return [
        SuiteInfo(
            suite_id=UUID(row.id),
            slug=row.slug,
            revision=row.revision,
            version=row.version,
            created_at=datetime.fromisoformat(row.created_at),
            baseline=repository.summary(before),
            candidate=repository.summary(after),
        )
        for row, before, after in session.execute(statement.limit(limit).offset(offset))
    ]


@router.get("/suites", dependencies=[Depends(query("limit", "offset"))])
def suites(session: Database, limit: Limit = 20, offset: Offset = 0) -> Page[SuiteInfo]:
    return Page[SuiteInfo](
        items=_suites(session, limit, offset),
        total=session.scalar(select(func.count()).select_from(models.Suite)) or 0,
    )


@router.get("/suites/{suite_id}", dependencies=[Depends(query())])
def suite_detail(session: Database, suite_id: Identifier) -> SuiteInfo:
    rows = _suites(session, 1, 0, suite_id)
    if not rows:
        raise missing()
    return rows[0]


@router.get("/runs", dependencies=[Depends(query("limit", "offset", "suite_id"))])
def runs(
    session: Database, suite_id: Identifier | None = None, limit: Limit = 20, offset: Offset = 0
) -> Page[RunInfo]:
    statement = select(models.Run, models.Suite).join(models.Suite)
    if suite_id is not None:
        _suite(session, suite_id)
        statement = statement.where(models.Run.suite_id == suite_id)
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    page = (
        statement.order_by(models.Suite.created_at.desc(), models.Suite.id.desc(), models.Run.role)
        .limit(limit)
        .offset(offset)
    )
    items = [
        RunInfo(
            **repository.summary(row).model_dump(),
            suite_id=UUID(suite.id),
            slug=suite.slug,
            revision=suite.revision,
            role=row.role,
            created_at=datetime.fromisoformat(suite.created_at),
        )
        for row, suite in session.execute(page)
    ]
    return Page[RunInfo](items=items, total=total)


@router.post(
    "/runs/replay",
    status_code=201,
    dependencies=[Depends(query())],
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": ReplayRequest.model_json_schema()}},
        }
    },
)
def replay_run(
    session: Database,
    request: Annotated[ReplayRequest, Depends(replay_request)],
    response: Response,
) -> Run:
    """Replay v1 (control) or v2 against v1. Persist both and return the candidate."""
    source = _suite(session, request.suite_id)
    if source.slug not in PRESETS or source.revision != 1:
        raise Problem(
            400, "invalid_input", "No bundled replay for this suite revision", "/suite_id"
        )
    report = replay(source.slug, control=request.version == "v1")
    repository.save(session, report)
    result = Run(summary=report.candidate, cases=[case.candidate for case in report.cases])
    session.commit()
    location = f"/api/runs/{result.summary.run_id}"
    response.headers["Location"] = location
    response.headers["Link"] = f'<{location}/diff?baseline_id={report.baseline.run_id}>; rel="diff"'
    return result


@router.get("/runs/{run_id}", dependencies=[Depends(query())])
def run_detail(session: Database, run_id: Identifier) -> Run:
    return repository.read_run(session, _run(session, run_id))


@router.get("/runs/{run_id}/diff", dependencies=[Depends(query("baseline_id"))])
def run_diff(session: Database, run_id: Identifier, baseline_id: Identifier) -> DiffReport:
    before, after = _run(session, baseline_id), _run(session, run_id)
    if before.role != "baseline" or after.role != "candidate":
        raise missing()
    original, current = _suite(session, before.suite_id), _suite(session, after.suite_id)
    if (original.slug, original.revision) != (current.slug, current.revision):
        raise Problem(400, "invalid_input", "Incompatible suite or revision", "/baseline_id")
    try:
        return repository.read_diff(session, current, before, after)
    except IncompatibleRuns:
        raise Problem(
            400, "invalid_input", "Incompatible case sets or scoring policy", "/baseline_id"
        ) from None


def create_app(database_url: str | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        engine = database_engine(database_url)
        try:
            initialize(engine)
            application.state.engine = engine
            yield
        finally:
            engine.dispose()

    application = FastAPI(title="PromptGuard", version="0.3.0", lifespan=lifespan)

    @application.exception_handler(Problem)
    async def problem(_: Request, exc: Problem) -> JSONResponse:
        return JSONResponse(exc.content, status_code=exc.status)

    @application.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        return await problem(
            request, Problem(400, "invalid_input", "Invalid path or query parameter")
        )

    @application.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        issue = (
            missing()
            if exc.status_code == 404
            else Problem(exc.status_code, "invalid_input", "Request rejected")
        )
        return await problem(request, issue)

    @application.exception_handler(Exception)
    @application.exception_handler(SQLAlchemyError)
    async def failed(request: Request, exc: Exception) -> JSONResponse:
        return await problem(
            request, Problem(500, "execution_error", "Operation could not complete")
        )

    @application.get("/health", dependencies=[Depends(query())])
    def health(session: Database) -> dict[str, str]:
        session.execute(select(1))
        return {"status": "ok"}

    application.include_router(router)
    return application


app = create_app()
