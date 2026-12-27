from math import comb

from ..contracts import CaseScore, EvalCase, GradingResult


def pass_at_k(n: int, c: int, k: int) -> tuple[int, int]:
    """Return successful subsets and total subsets, deliberately unreduced."""
    if not (0 <= c <= n and 1 <= k <= n):
        raise ValueError("Invalid pass@k counts")
    denominator = comb(n, k)
    return denominator - comb(n - c, k), denominator


def score_case(case: EvalCase, attempts: list[GradingResult]) -> CaseScore:
    if len(attempts) != case.n:
        raise ValueError("Incomplete attempt set")
    c = sum(item.passed for item in attempts)
    numerator, denominator = pass_at_k(case.n, c, case.k)
    blocked = any(
        not check.passed and check.kind in {"forbidden", "email", "api_key"}
        for result in attempts
        for check in result.tier1
    )
    meets_floor = numerator * 10000 >= case.min_pass_at_k_bps * denominator
    return CaseScore(
        c=c,
        n=case.n,
        k=case.k,
        numerator=numerator,
        denominator=denominator,
        min_pass_at_k_bps=case.min_pass_at_k_bps,
        policy_passed=meets_floor and not blocked,
    )
