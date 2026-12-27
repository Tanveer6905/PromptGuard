from datetime import UTC, datetime
from uuid import UUID, uuid4

from ..contracts import CaseDiff, DiffReport, EvalSuite, Reason, Run


class IncompatibleRuns(ValueError):
    """Historical snapshots do not have the same case or grading configuration."""


def build_report(
    baseline: Run,
    candidate: Run,
    *,
    suite_id: UUID,
    slug: str,
    revision: int,
    created_at: datetime,
) -> DiffReport:
    """Apply V1 decisions to ordered results, including those loaded from storage."""
    if len(baseline.cases) != len(candidate.cases):
        raise IncompatibleRuns("Mismatched case sets")
    cases = []
    for before, after in zip(baseline.cases, candidate.cases, strict=True):
        if (
            before.case_id != after.case_id
            or before.score.n != after.score.n
            or before.score.k != after.score.k
            or before.score.min_pass_at_k_bps != after.score.min_pass_at_k_bps
        ):
            raise IncompatibleRuns("Mismatched case order or scoring policy")
        reasons: list[Reason] = []
        if after.score.c < before.score.c or (
            before.score.policy_passed and not after.score.policy_passed
        ):
            reasons.append("regression")
        if not after.score.policy_passed:
            reasons.append("policy")
        cases.append(
            CaseDiff(case_id=before.case_id, baseline=before, candidate=after, reasons=reasons)
        )
    return DiffReport(
        version=1,
        suite_id=suite_id,
        slug=slug,
        revision=revision,
        created_at=created_at,
        baseline=baseline.summary,
        candidate=candidate.summary,
        cases=cases,
        gate="fail" if any(item.reasons for item in cases) else "pass",
    )


def compare(suite: EvalSuite, baseline: Run, candidate: Run) -> DiffReport:
    if [case.id for case in suite.cases] != [case.case_id for case in baseline.cases]:
        raise ValueError("Mismatched case order")
    return build_report(
        baseline,
        candidate,
        suite_id=uuid4(),
        slug=suite.slug,
        revision=suite.revision,
        created_at=datetime.now(UTC),
    )
