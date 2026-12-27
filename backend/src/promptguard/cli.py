"""Typer entrypoint. Stdout is exclusively a result, stderr a sanitized diagnostic."""

import json
from pathlib import Path
from typing import Annotated

import click
import typer

from . import service
from .contracts import CaseResult, RunSummary
from .ingest import PRESETS, InputError, load_recording, load_suite, preset

app = typer.Typer(
    help="Grade recorded LLM and agent attempts offline.",
    add_completion=False,
    pretty_exceptions_enable=False,
)
Seed = Annotated[str | None, typer.Option("--seed", help="Bundled preset ID.")]
SuiteFile = Annotated[Path | None, typer.Option("--suite", help="YAML or JSON evaluation suite.")]
AsJson = Annotated[bool, typer.Option("--json/--human", help="JSON report or text summary.")]


def _summary(summary: RunSummary) -> str:
    return f"{summary.label} {summary.passed_cases}/{summary.total_cases} cases"


def _detail(case: CaseResult) -> str:
    score = case.score
    failures = []
    for attempt in case.attempts:
        reasons: list[str] = [check.kind for check in attempt.tier1 if not check.passed]
        if attempt.tier2 == "fail":
            reasons.append("rubric")
        if reasons:
            failures.append(f"#{attempt.attempt} {','.join(reasons)}")
    metric = f"{score.c}/{score.n} pass@{score.k}={score.numerator}/{score.denominator}"
    return " ".join([metric, *failures])


@app.command("list-presets")
def list_presets(as_json: AsJson = False) -> None:
    """List offline replay datasets."""
    typer.echo(json.dumps({"items": PRESETS}) if as_json else "\n".join(PRESETS))


@app.command()
def run(
    seed: Seed = None,
    suite: SuiteFile = None,
    recording: Annotated[Path | None, typer.Option("--recording", "--traces")] = None,
    candidate: Annotated[
        bool, typer.Option("--candidate", help="Run the preset's v2 instead of v1.")
    ] = False,
    as_json: AsJson = False,
) -> None:
    """Grade one recording against policy. Presets default to the baseline."""
    if seed is not None and suite is None and recording is None:
        root = preset(seed)
        definition = load_suite(root / "suite.yaml")
        source = load_recording(root / ("v2.json" if candidate else "v1.json"))
    elif seed is None and suite is not None and recording is not None and not candidate:
        definition = load_suite(suite)
        source = load_recording(recording)
    else:
        raise InputError(
            "Use --seed [--candidate] or --suite and --recording", code="invalid_config"
        )

    result = service.run(definition, source)
    passed = result.summary.passed_cases == result.summary.total_cases
    if as_json:
        typer.echo(result.model_dump_json())
    else:
        typer.echo(f"{'PASS' if passed else 'FAIL'}  {_summary(result.summary)}")
        for item in result.cases:
            typer.echo(f"  {item.case_id}  {_detail(item)}")
    raise typer.Exit(0 if passed else 1)


@app.command()
def gate(
    seed: Seed = None,
    suite: SuiteFile = None,
    baseline: Annotated[Path | None, typer.Option("--baseline")] = None,
    candidate: Annotated[Path | None, typer.Option("--candidate")] = None,
    control: Annotated[
        bool, typer.Option("--control", help="Compare preset v1 to itself.")
    ] = False,
    as_json: AsJson = True,
) -> None:
    """Compare two recordings. JSON is the default for CI."""
    if seed is not None and suite is None and baseline is None and candidate is None:
        root = preset(seed)
        definition = load_suite(root / "suite.yaml")
        before = load_recording(root / "v1.json", "baseline")
        after = before if control else load_recording(root / "v2.json", "candidate")
    elif (
        seed is None
        and suite is not None
        and baseline is not None
        and candidate is not None
        and not control
    ):
        definition = load_suite(suite)
        before = load_recording(baseline, "baseline")
        after = load_recording(candidate, "candidate")
    else:
        raise InputError(
            "Use --seed [--control] or --suite, --baseline and --candidate", code="invalid_config"
        )

    report = service.gate(definition, before, after)
    from .storage.replay import persist_gate

    persist_gate(report)
    if as_json:
        typer.echo(report.model_dump_json())
    else:
        typer.echo(
            f"{report.gate.upper()}  {_summary(report.baseline)} -> {_summary(report.candidate)}"
        )
        for row in report.cases:
            typer.echo(
                f"  {row.case_id}  {_detail(row.baseline)} -> {_detail(row.candidate)}  {' '.join(row.reasons)}"
            )
    raise typer.Exit(0 if report.gate == "pass" else 1)


def main() -> None:
    try:
        status = typer.main.get_command(app).main(standalone_mode=False)
    except InputError as exc:
        error = {"code": exc.code, "message": str(exc), "path": exc.path}
    except (click.ClickException, click.Abort):
        error = {
            "code": "invalid_config",
            "message": "Invalid command or flags. See --help.",
            "path": None,
        }
    except Exception:
        error = {
            "code": "execution_error",
            "message": "Evaluation could not complete",
            "path": None,
        }
    else:
        raise SystemExit(status)
    typer.echo(json.dumps({"error": error}), err=True)
    raise SystemExit(2)


if __name__ == "__main__":
    main()
