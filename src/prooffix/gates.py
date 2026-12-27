"""The two gates. ProofFix runs the tests itself; Codex never grades its own work."""

from __future__ import annotations

import json
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .codex import clean_env
from .traceback_parser import TraceAnalysis

RED_RUNS = 3
TEST_TIMEOUT_SECONDS = 180
_PROBE = Path(__file__).parent / "probe"


@dataclass(frozen=True)
class TestRun:
    __test__ = False
    exit: int
    tests: dict[str, dict] = field(default_factory=dict)
    problem: str | None = None

    @property
    def passed(self) -> int:
        return sum(t["outcome"] == "passed" for t in self.tests.values())

    @property
    def failed(self) -> list[str]:
        return [name for name, t in self.tests.items() if t["outcome"] == "failed"]

    @property
    def ok(self) -> bool:
        return self.problem is None and self.exit == 0


@dataclass(frozen=True)
class GateResult:
    passed: bool
    detail: str
    run: TestRun | None = None


def run_pytest(checkout: Path, python: str, *arguments: str) -> TestRun:
    with tempfile.TemporaryDirectory(prefix="prooffix-") as scratch:
        out = Path(scratch) / "result.json"
        command = [python, "-m", "pytest", "-q", "-p", "prooffix_probe", "-p", "no:cacheprovider", *arguments]
        env = clean_env(PYTHONPATH=str(_PROBE), PROOFFIX_PROBE_OUT=str(out), PYTHONDONTWRITEBYTECODE="1")
        try:
            result = subprocess.run(
                command, cwd=checkout, env=env, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=TEST_TIMEOUT_SECONDS, stdin=subprocess.DEVNULL, check=False,
            )
        except subprocess.TimeoutExpired:
            return TestRun(-1, problem=f"The tests did not finish within {TEST_TIMEOUT_SECONDS} seconds.")
        if not out.is_file():
            return TestRun(result.returncode, problem="Pytest did not run: " + (result.stderr or result.stdout)[-800:].strip())
        data = json.loads(out.read_text(encoding="utf-8"))
    problem = None
    if data["collection_errors"]:
        problem = "Pytest could not load a test: " + data["collection_errors"][0]["message"]
    return TestRun(result.returncode, data["tests"], problem)


def _innermost_repo_frame(frames: list[dict], checkout: Path) -> tuple[str, str] | None:
    root = checkout.resolve()
    for frame in reversed(frames):
        path = Path(frame["path"])
        path = (path if path.is_absolute() else root / path).resolve()
        if path.is_relative_to(root):
            relative = path.relative_to(root)
            if not {"site-packages", ".venv", "venv"} & set(relative.parts):
                return relative.as_posix(), frame["function"]
    return None


def _why_not_red(run: TestRun, checkout: Path, analysis: TraceAnalysis) -> str | None:
    """Return why this run is not the reported failure, or None if it is."""
    if run.problem:
        return run.problem
    if len(run.tests) != 1:
        return f"Expected exactly 1 test in the file, found {len(run.tests)}."
    test = next(iter(run.tests.values()))
    if test["outcome"] != "failed":
        return f"The test {test['outcome']} instead of failing, so the bug was not reproduced."
    wanted = analysis.exception_type.rsplit(".", 1)[-1]
    if test["stage"] != "call" or test.get("exception") != wanted:
        return f"The test failed with {test.get('exception')} during {test['stage']}, not with {wanted}."
    target = (analysis.target.repository_path, analysis.target.function)
    actual = _innermost_repo_frame(test["frames"], checkout)
    if actual != target:
        where = f"{actual[1]} ({actual[0]})" if actual else "code outside the project"
        return f"{wanted} was raised in {where}, not in {target[1]} ({target[0]})."
    return None


def red_gate(checkout: Path, test_file: Path, analysis: TraceAnalysis, python: str) -> GateResult:
    """Pass only if the test fails like production did, every time."""
    for number in range(1, RED_RUNS + 1):
        run = run_pytest(checkout, python, test_file.name)
        reason = _why_not_red(run, checkout, analysis)
        if reason:
            return GateResult(False, f"Run {number} of {RED_RUNS}: {reason}", run)
    return GateResult(True, f"{analysis.exception_type} in {analysis.target.function}, {RED_RUNS} runs out of {RED_RUNS}", run)


def green_gate(clean_checkout: Path, test_name: str, python: str) -> GateResult:
    """Pass only if the new test and the full suite pass on a clean checkout."""
    new = run_pytest(clean_checkout, python, test_name)
    if not new.ok or new.passed != 1:
        test = next(iter(new.tests.values()), {})
        return GateResult(False, "The new test still fails: " + (
            new.problem or f"{test.get('exception', test.get('outcome'))}: {test.get('message', '')}"), new)
    suite = run_pytest(clean_checkout, python)
    if not suite.ok:
        return GateResult(False, "The full test suite fails: " + (suite.problem or ", ".join(suite.failed)), suite)
    if not any(name.split("::")[0] == test_name for name in suite.tests):
        suite = TestRun(suite.exit, {**suite.tests, **new.tests})
    return GateResult(True, f"{suite.passed} passed", suite)
