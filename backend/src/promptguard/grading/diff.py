from datetime import UTC, datetime
from uuid import uuid4

from ..contracts import CaseDiff, DiffReport, EvalSuite, Reason, Run


def compare(suite: EvalSuite, baseline: Run, candidate: Run) -> DiffReport:
    cases = []
    for case, before, after in zip(suite.cases, baseline.cases, candidate.cases, strict=True):
        if not case.id == before.case_id == after.case_id:
            raise ValueError("Mismatched case order")
        reasons: list[Reason] = []
        if after.score.c < before.score.c or (
            before.score.policy_passed and not after.score.policy_passed
        ):
            reasons.append("regression")
        if not after.score.policy_passed:
            reasons.append("policy")
        cases.append(CaseDiff(case_id=case.id, baseline=before, candidate=after, reasons=reasons))
    return DiffReport(
        version=1,
        suite_id=uuid4(),
        slug=suite.slug,
        revision=suite.revision,
        created_at=datetime.now(UTC),
        baseline=baseline.summary,
        candidate=candidate.summary,
        cases=cases,
        gate="fail" if any(item.reasons for item in cases) else "pass",
    )
