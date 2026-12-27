"""Pytest plugin that records exactly how each test ended, as JSON.

It runs inside the target project's pytest, so it uses only pytest and the
standard library. Real exception objects are read here, so nothing has to be
guessed from printed output.
"""

import json
import os

import pytest

_tests = {}
_collection_errors = []


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    report = (yield).get_result()
    entry = _tests.setdefault(item.nodeid, {"outcome": "passed"})
    if report.skipped:
        entry["outcome"] = "xfailed" if hasattr(report, "wasxfail") else "skipped"
    if report.failed:
        entry.update(outcome="failed", stage=report.when)
        if call.excinfo is not None:
            entry["exception"] = call.excinfo.type.__name__
            entry["message"] = str(call.excinfo.value)[:500]
            entry["frames"] = [
                {"path": str(f.path), "line": f.lineno + 1, "function": f.frame.code.raw.co_name}
                for f in call.excinfo.traceback
            ]


def pytest_collectreport(report):
    if report.failed:
        _collection_errors.append({"node": report.nodeid, "message": str(report.longrepr)[-800:]})


def pytest_sessionfinish(session, exitstatus):
    with open(os.environ["PROOFFIX_PROBE_OUT"], "w", encoding="utf-8") as out:
        json.dump({"exit": int(exitstatus), "tests": _tests, "collection_errors": _collection_errors}, out)
