"""Command-line entry point for ProofFix."""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Sequence

from .codex import CodexError
from .repair import Outcome, repair
from .report import could_not_prove, open_pull_request, pull_request_body
from .repository import RepositorySetupError, is_local_repository, prepare_repository
from .traceback_parser import parse_traceback


_REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class UserInputError(Exception):
    """An actionable problem with the user's command or input files."""


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="prooffix",
        description="Reproduce a Python traceback, propose a tested fix, and open a pull request.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="start a repair attempt from a traceback")
    run.add_argument("trace", type=Path, help="path to a Python stack-trace text file")
    run.add_argument("--repo", required=True, metavar="REPO", help="GitHub OWNER/NAME, or the folder of a local Git repository")
    run.add_argument("--no-pr", action="store_true", help="prove the fix but do not push or open a pull request")
    run.add_argument("--attempts", type=int, default=3, choices=range(1, 6), help="tries for the test and for the patch (default: 3)")
    run.add_argument("--python", default=sys.executable, help="Python that has the project's dependencies and pytest")
    run.add_argument(
        "--workspace",
        type=Path,
        default=Path.cwd() / ".prooffix" / "runs",
        help="directory for isolated checkouts (default: .prooffix/runs in the current directory)",
    )
    run.add_argument("--model", help="Codex model (default: PROOFFIX_MODEL, then your Codex settings)")
    return parser


def _validate_inputs(trace_path: Path, repository: str) -> str:
    if not is_local_repository(repository) and not _REPOSITORY_RE.fullmatch(repository):
        raise UserInputError(
            f"Invalid repository '{repository}'. Use GitHub OWNER/NAME, for example octo/widget, "
            "or the folder of a local Git repository."
        )

    if not trace_path.exists():
        raise UserInputError(f"Trace file not found: {trace_path}")
    if not trace_path.is_file():
        raise UserInputError(f"Trace path is not a file: {trace_path}")

    try:
        trace_text = trace_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise UserInputError(f"Cannot read trace file '{trace_path}': {exc}") from exc

    if not trace_text.strip():
        raise UserInputError(f"Trace file is empty: {trace_path}")
    return trace_text


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    parser = _parser()
    args = parser.parse_args(argv)

    try:
        trace_text = _validate_inputs(args.trace, args.repo)
    except UserInputError as exc:
        print(f"prooffix: error: {exc}", file=sys.stderr)
        return 2

    try:
        prepared = prepare_repository(args.repo, args.workspace)
    except RepositorySetupError as exc:
        print(f"prooffix: repository setup failed: {exc}", file=sys.stderr)
        return 1

    if args.model:
        os.environ["PROOFFIX_MODEL"] = args.model
    report = prepared.path.parent / f"{prepared.path.name}-report.md"
    print(f"Checkout: {prepared.path}")
    analysis = parse_traceback(trace_text, prepared.path)
    try:
        if analysis.reproducible_target_found:
            target = analysis.target
            print(f"Error: {analysis.exception_type} in {target.function} ({target.repository_path}:{target.line})")
            outcome = repair(repository=args.repo, prepared=prepared, trace_text=trace_text,
                             analysis=analysis, python=args.python, attempts=args.attempts)
        else:
            outcome = Outcome(missing=analysis.reason or "A clear stack trace",
                              next_step="Use the complete stack trace from this repository's code and run again")

        if not outcome.proved:
            text = could_not_prove(analysis, outcome)
            report.write_text(text, encoding="utf-8")
            print(f"\n{text}\nReport: {report}")
            return 3

        report.write_text(pull_request_body(analysis, outcome), encoding="utf-8")
        print(f"\nPROVED\n  Before: {outcome.red}\n  After:  {outcome.green}\n\n{outcome.diff}\n")
        if args.no_pr or is_local_repository(args.repo):
            print(f"No pull request opened. The fix is on branch {prepared.branch} in the checkout.\nReport: {report}")
        else:
            print(f"Pull request: {open_pull_request(args.repo, prepared, analysis, report)}")
        return 0
    except (CodexError, RepositorySetupError) as exc:
        print(f"prooffix: error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
