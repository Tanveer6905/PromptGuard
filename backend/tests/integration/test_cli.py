"""Run the installed console script (Windows launcher or POSIX executable)."""

import json
import os
import shutil
import subprocess
import sysconfig
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from promptguard.api import create_app
from promptguard.contracts import DiffReport, Run
from promptguard.ingest import PRESETS, SUITE_BYTES, load_suite, preset


def launch(cwd: Path, status: int, *args: str) -> str:
    executable = shutil.which("promptguard", path=sysconfig.get_path("scripts"))
    assert executable, "Install the project to exercise the console entrypoint"
    env = {
        **os.environ,
        "PYTHONWARNINGS": "error",
        "PYTHONUTF8": "1",
        "DATABASE_URL": f"sqlite:///{(cwd / 'cli.db').as_posix()}",
    }
    env.pop("PYTHONPATH", None)
    process = subprocess.run(
        [executable, *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    assert process.returncode == status, process.stderr
    assert "Traceback" not in process.stderr + process.stdout
    if status == 2:
        assert process.stdout == ""
        assert set(json.loads(process.stderr)["error"]) == {"code", "path", "message"}
        return process.stderr
    assert process.stderr == ""
    return process.stdout


@pytest.mark.parametrize("slug", PRESETS)
def test_installed_gate(tmp_path: Path, slug: str) -> None:
    control = launch(tmp_path, 0, "gate", "--seed", slug, "--control")
    assert DiffReport.model_validate_json(control).gate == "pass"
    result = launch(tmp_path, 1, "gate", "--seed", slug, "--json")
    report = DiffReport.model_validate_json(result)
    assert report.gate == "fail"
    assert "pg_test_" not in result and "example.invalid" not in result
    with TestClient(create_app(f"sqlite:///{(tmp_path / 'cli.db').as_posix()}")) as client:
        stored = client.get(
            f"/api/runs/{report.candidate.run_id}/diff?baseline_id={report.baseline.run_id}"
        )
        assert DiffReport.model_validate_json(stored.content) == report


def test_single_and_listing(tmp_path: Path) -> None:
    assert json.loads(launch(tmp_path, 0, "list-presets", "--json")) == {"items": list(PRESETS)}
    baseline = launch(tmp_path, 0, "run", "--seed", "support", "--json")
    assert Run.model_validate_json(baseline).summary.passed_cases == 5
    text = launch(tmp_path, 1, "run", "--seed", "flaky", "--candidate", "--human")
    assert "3/5 pass@2=9/10" in text


def test_external_files(tmp_path: Path) -> None:
    root = preset("support")
    suite = tmp_path / "custom.json"
    suite.write_text(load_suite(root / "suite.yaml").model_dump_json())
    for source in ("v1.json", "v2.json"):
        (tmp_path / source).write_bytes((root / source).read_bytes())
    args = ("gate", "--suite", suite.name, "--baseline", "v1.json", "--candidate", "v2.json")
    assert "5/5 cases -> v2 3/5 cases" in launch(tmp_path, 1, *args, "--human")
    assert "PASS" in launch(tmp_path, 0, "run", "--suite", suite.name, "--recording", "v1.json")
    (tmp_path / "v2.json").write_text("broken alex@example.invalid")
    error = launch(tmp_path, 2, *args)
    assert "malformed" in error and "alex" not in error
    suite.write_bytes(b" " * (SUITE_BYTES + 1))
    assert "limit_exceeded" in launch(tmp_path, 2, *args)


@pytest.mark.parametrize(
    "args",
    [
        ("gate", "--bad-flag"),
        ("run", "--seed", "bad@example.invalid"),
        ("gate", "--seed"),
        ("gate", "--suite", "missing"),
        ("gate", "--seed", "support", "--candidate", "bogus"),
        ("run", "--suite", "missing", "--recording", "missing"),
        ("unknown",),
        (),
    ],
)
def test_cli_errors(tmp_path: Path, args: tuple[str, ...]) -> None:
    assert "example.invalid" not in launch(tmp_path, 2, *args)
