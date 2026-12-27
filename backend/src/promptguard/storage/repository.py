"""Transactional persistence. Callers own the transaction and close the session."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..contracts import CaseResult, DiffReport, Run, RunSummary
from ..grading.diff import build_report
from . import models


def _validate(summary: RunSummary, cases: list[CaseResult]) -> None:
    if (
        len(cases) != summary.total_cases
        or sum(c.score.policy_passed for c in cases) != summary.passed_cases
    ):
        raise ValueError("Inconsistent case count")
    for case in cases:
        if (
            len(case.attempts) != case.score.n
            or sum(a.passed for a in case.attempts) != case.score.c
        ):
            raise ValueError("Inconsistent attempt count")
        for index, attempt in enumerate(case.attempts, 1):
            if attempt.case_id != case.case_id or attempt.attempt != index:
                raise ValueError("Mismatched attempt")


def save(session: Session, report: DiffReport) -> None:
    if any(
        row.case_id != row.baseline.case_id or row.case_id != row.candidate.case_id
        for row in report.cases
    ):
        raise ValueError("Mismatched case sets")
    suite_id = str(report.suite_id)
    session.add(
        models.Suite(
            id=suite_id,
            slug=report.slug,
            revision=report.revision,
            version=report.version,
            created_at=report.created_at.isoformat(timespec="microseconds").replace("+00:00", "Z"),
        )
    )
    session.flush()
    for role, summary, cases in (
        ("baseline", report.baseline, [row.baseline for row in report.cases]),
        ("candidate", report.candidate, [row.candidate for row in report.cases]),
    ):
        _validate(summary, cases)
        run_id = str(summary.run_id)
        session.add(
            models.Run(
                id=run_id,
                suite_id=suite_id,
                role=role,
                label=summary.label,
                passed_cases=summary.passed_cases,
                total_cases=summary.total_cases,
            )
        )
        session.flush()
        session.add_all(
            models.CaseResult(
                run_id=run_id,
                case_id=case.case_id,
                position=position,
                score=case.score.model_dump(mode="json"),
                attempts=[a.model_dump(mode="json") for a in case.attempts],
            )
            for position, case in enumerate(cases)
        )
    session.flush()


def summary(row: models.Run) -> RunSummary:
    return RunSummary(
        run_id=UUID(row.id),
        label=row.label,
        passed_cases=row.passed_cases,
        total_cases=row.total_cases,
    )


def read_run(session: Session, row: models.Run) -> Run:
    records = session.scalars(
        select(models.CaseResult)
        .where(models.CaseResult.run_id == row.id)
        .order_by(models.CaseResult.position)
    )
    cases = [CaseResult.model_validate(record, from_attributes=True) for record in records]
    result = Run(summary=summary(row), cases=cases)
    _validate(result.summary, cases)
    return result


def read_diff(
    session: Session, suite: models.Suite, baseline: models.Run, candidate: models.Run
) -> DiffReport:
    before = read_run(session, baseline)
    after = read_run(session, candidate)
    return build_report(
        before,
        after,
        suite_id=UUID(suite.id),
        slug=suite.slug,
        revision=suite.revision,
        created_at=datetime.fromisoformat(suite.created_at),
    )
