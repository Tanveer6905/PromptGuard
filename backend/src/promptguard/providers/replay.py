from ..contracts import EvalCase, EvalSuite, Judgment, Recording, TraceRecord
from ..ingest import InputError
from .base import Provider


class ReplayProvider(Provider):
    def __init__(self, recording: Recording, role: str = "recording"):
        self.recording = recording
        self.path = f"/{role}/traces"
        self.index: dict[tuple[str, int], TraceRecord] = {}
        for i, trace in enumerate(recording.traces):
            key = (trace.case_id, trace.attempt)
            if key in self.index:
                raise InputError("Duplicate attempt", f"{self.path}/{i}/attempt")
            self.index[key] = trace

    def validate(self, suite: EvalSuite) -> None:
        if (self.recording.suite_slug, self.recording.revision) != (suite.slug, suite.revision):
            raise InputError("Recording does not match suite", self.path)
        cases = {case.id: case for case in suite.cases}
        for i, trace in enumerate(self.recording.traces):
            case = cases.get(trace.case_id)
            if case is None or trace.attempt > case.n:
                raise InputError("Unexpected attempt", f"{self.path}/{i}")
            if trace.judgment and (not case.rubric or trace.judgment.rubric_id != case.rubric.id):
                raise InputError("Mismatched rubric", f"{self.path}/{i}/judgment")
        if len(self.index) != sum(case.n for case in suite.cases):
            raise InputError("Missing attempt", self.path)

    def trace(self, case: EvalCase, attempt: int) -> TraceRecord:
        return self.index[case.id, attempt]

    def judge(self, case: EvalCase, trace: TraceRecord) -> Judgment:
        if trace.judgment is None:
            raise InputError("Missing eligible judgment", self.path)
        return trace.judgment
