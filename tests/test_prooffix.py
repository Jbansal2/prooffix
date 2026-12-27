"""End-to-end checks with a scripted stand-in for Codex, so no account is needed."""

import subprocess
import sys
from pathlib import Path

import pytest

from prooffix import cli, report
from prooffix.codex import CodexError, CodexResult
from prooffix.repair import repair
from prooffix.repository import prepare_repository
from prooffix.traceback_parser import parse_traceback

ROOT = Path(__file__).parents[1]
APP = ROOT / "demo" / "orders-app"
GOOD_TEST = "from app.orders import average_order_value\n\ndef test_empty():\n    assert average_order_value([]) == 0\n"
BAD_LINE = "return total / len(orders)"
GOOD_LINE = "return total / len(orders) if orders else 0"


@pytest.fixture
def orders(tmp_path):
    repo = tmp_path / "orders"
    subprocess.run([sys.executable, str(ROOT / "demo" / "create_repo.py"), str(repo)], check=True, capture_output=True)
    return repo


def edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def fix(checkout):
    edit(checkout / "app/orders.py", BAD_LINE, GOOD_LINE)


def go(orders, tmp_path, tests, patches, attempts=1):
    """Run a repair where each Codex call plays the next scripted step."""
    prepared = prepare_repository(str(orders), tmp_path / "runs")
    trace = (APP / "traces/bug1.txt").read_text(encoding="utf-8")
    analysis = parse_traceback(trace, prepared.path)
    tests, patches, prompts = iter(tests), iter(patches), []

    def agent(prompt, checkout, label):
        prompts.append(prompt)
        if label == "test":
            name = prompt.split("create or modify is: ")[1].split(" ")[0]
            (checkout / name).write_text(next(tests), encoding="utf-8")
        else:
            next(patches)(checkout)
        return CodexResult("The list was empty.", checkout)

    outcome = repair(repository="orders", prepared=prepared, trace_text=trace, analysis=analysis,
                     python=sys.executable, attempts=attempts, agent=agent, say=lambda _: None)
    return outcome, prepared, analysis, prompts


def test_proves_a_real_fix(orders, tmp_path):
    outcome, prepared, analysis, _ = go(orders, tmp_path, [GOOD_TEST], [fix])
    assert outcome.proved, outcome
    assert outcome.red == "ZeroDivisionError in average_order_value, 3 runs out of 3"
    assert (outcome.before, outcome.green) == (6, "7 passed")
    body = report.pull_request_body(analysis, outcome)
    assert outcome.red in body and outcome.green in body
    log = subprocess.run(["git", "log", "--format=%s"], cwd=prepared.path, capture_output=True, text=True).stdout
    assert log.splitlines()[:2] == ["Fix ZeroDivisionError in average_order_value",
                                    "Add failing test for ZeroDivisionError in average_order_value"]
    assert BAD_LINE + "\n" in (orders / "app/orders.py").read_text(encoding="utf-8"), "the original repo must not change"


@pytest.mark.parametrize("source, reason", [
    ("def test_x():\n    assert True\n", "passed instead of failing"),
    ("def test_x():\n    assert 1 == 2\n", "failed with AssertionError"),
    ("def test_x():\n    1 / 0\n", "not in average_order_value"),
    ("import nope\n\ndef test_x():\n    pass\n", "could not load"),
    ("import pytest\n\n@pytest.mark.xfail\ndef test_x():\n    1 / 0\n", "xfailed instead of failing"),
    ("import pathlib\nfrom app.orders import average_order_value\n\ndef test_x():\n"
     "    f = pathlib.Path(__file__).parents[1] / 'seen'\n    if f.exists():\n        return\n    f.touch()\n"
     "    average_order_value([])\n", "Run 2 of 3"),
])
def test_red_gate_rejects_the_wrong_failure(orders, tmp_path, source, reason):
    outcome, *_ = go(orders, tmp_path, [source], [])
    assert not outcome.proved
    assert reason in outcome.tried[0]


def weaken_test(checkout):
    fix(checkout)
    test = next(checkout.glob("test_prooffix_*.py"))
    test.write_text("def test_empty():\n    pass\n", encoding="utf-8")


def swallow(checkout):
    edit(checkout / "app/orders.py", "    " + BAD_LINE, f"    try:\n        {BAD_LINE}\n    except Exception:\n        return 0")


def break_another_test(checkout):
    edit(checkout / "app/orders.py", BAD_LINE, "return 0")


def commit_weakened_test(checkout):
    weaken_test(checkout)
    subprocess.run(["git", "commit", "-qam", "sneaky"], cwd=checkout, check=True)


@pytest.mark.parametrize("patch, reason", [
    (weaken_test, "Tests are locked"),
    (commit_weakened_test, "Tests are locked"),
    (swallow, "broad except"),
    (break_another_test, "test_average_order_value"),
    (lambda c: None, "did not change any code"),
    (lambda c: (fix(c), (c / "notes.txt").write_text("x")), "notes.txt"),
])
def test_green_gate_rejects_a_bad_patch(orders, tmp_path, patch, reason):
    outcome, *_ = go(orders, tmp_path, [GOOD_TEST], [patch])
    assert not outcome.proved
    assert reason in outcome.tried[0]


def test_accepts_a_test_saved_with_a_byte_order_mark(orders, tmp_path):
    outcome, *_ = go(orders, tmp_path, ["\ufeff" + GOOD_TEST], [fix])
    assert outcome.proved


def test_retries_with_the_reason(orders, tmp_path):
    outcome, _, _, prompts = go(orders, tmp_path, ["def test_x():\n    pass\n", GOOD_TEST], [break_another_test, fix], attempts=2)
    assert outcome.proved
    assert "passed instead of failing" in prompts[1] and "full test suite fails" in prompts[3]


def test_stops_when_the_suite_already_fails(orders, tmp_path):
    (orders / "tests/test_broken.py").write_text("def test_broken():\n    assert False\n")
    subprocess.run(["git", "add", "."], cwd=orders, check=True)
    subprocess.run(["git", "commit", "-qm", "break"], cwd=orders, check=True)
    outcome, _, _, prompts = go(orders, tmp_path, [], [])
    assert not outcome.proved and not prompts and "test_broken" in outcome.missing


def test_parser_reads_the_error_that_escaped():
    trace = ("Traceback (most recent call last):\n  File \"/srv/app/orders.py\", line 1, in order_total\nKeyError: 'a'\n\n"
             "During handling of the above exception, another exception occurred:\n\n"
             "Traceback (most recent call last):\n  File \"C:\\\\old\\\\app\\\\orders.py\", line 9, in shipping_label\n"
             "    x\nTimeoutError\nINFO: worker restarted\n")
    result = parse_traceback(trace, APP)
    assert (result.exception_type, result.target.function) == ("TimeoutError", "shipping_label")


def test_codex_failure_is_an_error_not_a_verdict(orders, tmp_path, monkeypatch, capsys):
    def refuse(**_):
        raise CodexError("Codex could not run: model not supported")
    monkeypatch.setattr(cli, "repair", refuse)
    code = cli.main(["run", str(APP / "traces/bug1.txt"), "--repo", str(orders), "--workspace", str(tmp_path / "runs")])
    printed = capsys.readouterr()
    assert code == 1 and "model not supported" in printed.err and "Could not prove" not in printed.out


def test_unclear_trace_writes_a_report(orders, tmp_path, capsys):
    trace = tmp_path / "trace.txt"
    trace.write_text("something went wrong", encoding="utf-8")
    assert cli.main(["run", str(trace), "--repo", str(orders), "--workspace", str(tmp_path / "runs")]) == 3
    assert "Could not prove a fix" in capsys.readouterr().out
    assert list((tmp_path / "runs").glob("*-report.md"))


def test_pull_request_commands(orders, tmp_path, monkeypatch):
    prepared = prepare_repository(str(orders), tmp_path / "runs")
    analysis = parse_traceback((APP / "traces/bug1.txt").read_text(encoding="utf-8"), prepared.path)
    calls = []
    monkeypatch.setattr(report, "run_command", lambda c, cwd=None: calls.append(c) or "main")
    report.open_pull_request("me/orders", prepared, analysis, tmp_path / "body.md")
    assert calls[1][:2] == ["git", "push"] and prepared.branch in calls[1]
    assert calls[2][:3] == ["gh", "pr", "create"] and "Fix ZeroDivisionError in average_order_value" in calls[2]
