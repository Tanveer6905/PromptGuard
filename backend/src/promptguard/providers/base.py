from abc import ABC, abstractmethod

from ..contracts import EvalCase, Judgment, TraceRecord


class Provider(ABC):
    @abstractmethod
    def trace(self, case: EvalCase, attempt: int) -> TraceRecord:
        """Observe exactly one attempt, without executing any returned tools."""

    @abstractmethod
    def judge(self, case: EvalCase, trace: TraceRecord) -> Judgment:
        """Evaluate an eligible observation only after deterministic checks pass."""
