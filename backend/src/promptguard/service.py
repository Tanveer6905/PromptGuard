"""In-memory orchestration shared by the CLI and future transports."""

from uuid import uuid4

from .contracts import CaseResult, DiffReport, EvalSuite, Recording, Run, RunSummary
from .grading.diff import compare
from .grading.metrics import score_case
from .grading.tier2 import grade_attempt
from .providers.base import Provider
from .providers.replay import ReplayProvider


def evaluate(suite: EvalSuite, provider: Provider, label: str) -> Run:
    cases = []
    for case in suite.cases:
        attempts = [grade_attempt(case, i, provider) for i in range(1, case.n + 1)]
        cases.append(
            CaseResult(case_id=case.id, score=score_case(case, attempts), attempts=attempts)
        )
    summary = RunSummary(
        run_id=uuid4(),
        label=label,
        total_cases=len(cases),
        passed_cases=sum(row.score.policy_passed for row in cases),
    )
    return Run(summary=summary, cases=cases)


def run(suite: EvalSuite, recording: Recording) -> Run:
    provider = ReplayProvider(recording)
    provider.validate(suite)
    return evaluate(suite, provider, recording.label)


def gate(suite: EvalSuite, baseline: Recording, candidate: Recording) -> DiffReport:
    before = ReplayProvider(baseline, "baseline")
    after = ReplayProvider(candidate, "candidate")
    before.validate(suite)
    after.validate(suite)
    return compare(
        suite, evaluate(suite, before, baseline.label), evaluate(suite, after, candidate.label)
    )
