from itertools import combinations

import pytest

from promptguard.grading.metrics import pass_at_k


def test_exact_subset_counts() -> None:
    for n in range(1, 9):
        for c in range(n + 1):
            for k in range(1, n + 1):
                samples = list(combinations(range(n), k))
                assert pass_at_k(n, c, k) == (sum(min(s) < c for s in samples), len(samples))
    assert pass_at_k(20, 10, 10) == (184755, 184756)


@pytest.mark.parametrize(("n", "c", "k"), [(0, 0, 1), (2, -1, 1), (2, 3, 1), (2, 1, 0), (2, 1, 3)])
def test_invalid_counts(n: int, c: int, k: int) -> None:
    with pytest.raises(ValueError):
        pass_at_k(n, c, k)
