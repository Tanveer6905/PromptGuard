from ..contracts import EvalCase, GradingResult, Tier2
from ..providers.base import Provider
from .tier1 import tier1


def grade_attempt(case: EvalCase, attempt: int, provider: Provider) -> GradingResult:
    trace = provider.trace(case, attempt)
    if (trace.case_id, trace.attempt) != (case.id, attempt):
        raise RuntimeError("Provider returned wrong attempt")
    findings = tier1(case.checks, trace)
    status: Tier2
    if any(not item.passed for item in findings):
        status = "skipped"
    elif case.rubric is None:
        status = "disabled"
    else:
        verdict = provider.judge(case, trace)
        if verdict.rubric_id != case.rubric.id:
            raise RuntimeError("Provider returned wrong judgment")
        status = "pass" if verdict.passed else "fail"

    return GradingResult(
        case_id=case.id,
        attempt=attempt,
        latency_ms=trace.latency_ms,
        input_tokens=trace.input_tokens,
        output_tokens=trace.output_tokens,
        tier1=findings,
        rubric_id=case.rubric.id if case.rubric else None,
        tier2=status,
        passed=status in ("disabled", "pass"),
    )
