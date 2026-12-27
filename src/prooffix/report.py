"""Pull request text, and the report written when nothing could be proved."""

from __future__ import annotations

from pathlib import Path

from .repair import Outcome
from .repository import PreparedRepository, run_command
from .traceback_parser import TraceAnalysis


def pull_request_title(analysis: TraceAnalysis) -> str:
    return f"Fix {analysis.exception_type.rsplit('.', 1)[-1]} in {analysis.target.function}"


def pull_request_body(analysis: TraceAnalysis, outcome: Outcome) -> str:
    return f"""## Root cause

{outcome.root_cause or "See the diff."}

## Proof

| Gate | Result |
|---|---|
| Red, before the fix | {outcome.red} |
| Green, after the fix | {outcome.green} on a clean checkout |

- New test: `{outcome.test_name}`, unchanged by the fix
- Existing tests that passed before: {outcome.before}

Tests only prove what they check, so please review the change before merging.

Opened by ProofFix.
"""


def could_not_prove(analysis: TraceAnalysis, outcome: Outcome) -> str:
    where = f" in {analysis.target.function}" if analysis.target else ""
    tried = "\n".join(f"- {' '.join(item.split())}" for item in outcome.tried) or "- Read the stack trace"
    return f"""# Could not prove a fix

**Error:** {analysis.exception_type or "Unknown"}{where}

**Tried**
{tried}

**Missing:** {outcome.missing}

**Next:** {outcome.next_step}

No pull request was opened.
"""


def open_pull_request(repository: str, prepared: PreparedRepository, analysis: TraceAnalysis, body_file: Path) -> str:
    base = run_command(["gh", "repo", "view", repository, "--json", "defaultBranchRef", "--jq", ".defaultBranchRef.name"])
    run_command(["git", "push", "--quiet", "--set-upstream", "origin", prepared.branch], cwd=prepared.path)
    return run_command(["gh", "pr", "create", "--repo", repository, "--base", base, "--head", prepared.branch,
                        "--title", pull_request_title(analysis), "--body-file", str(body_file)], cwd=prepared.path)
