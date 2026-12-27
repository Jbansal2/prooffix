# ProofFix workshop research

Research checked against live documentation on 2026-12-27. Each factual statement below is linked to a source; where behavior depends on runtime details or is not specified by those sources, it is marked **UNVERIFIED**.

## 1. Codex CLI from Python on Windows

Use `codex exec` for a non-interactive, scripted run. The confirmed flags are `--sandbox workspace-write`, `--cd <repo-path>` (or `-C`), and `--output-last-message <path>` (or `-o`). `--json` emits machine-readable JSONL progress; pair it with `--output-last-message` to capture the final assistant message separately. Codex CLI authentication must already be configured. Sources: [Codex CLI reference](https://developers.openai.com/codex/cli/reference), [Codex CLI overview](https://developers.openai.com/codex/cli).

Python `subprocess.run` example (argument list avoids shell quoting; on Windows this invokes the executable found on PATH):

```python
import subprocess

result = subprocess.run(
    ["codex", "exec", "--json", "--sandbox", "workspace-write",
     "--cd", str(repo_dir), "--output-last-message", str(repo_dir / "codex-final.txt"),
     "-",],
    input=prompt,
    text=True,
    capture_output=True,
    check=False,
)
```

The final `-` tells Codex to read the prompt from stdin. `result.stdout` is JSONL when `--json` is used, `result.stderr` contains diagnostics, and the final answer is written to `codex-final.txt`. Pass a timeout to `subprocess.run` in a real CLI. Confirmed CLI semantics: [Codex CLI reference](https://developers.openai.com/codex/cli/reference). **UNVERIFIED:** this exact Python snippet has not been executed against a Windows installation; executable PATH resolution, Windows sandbox provisioning, and model/auth setup vary by machine. Verify `codex exec --help` on the workshop machine.

## 2. Machine-readable pytest failure identity

Use the `pytest-json-report` plugin, which writes test results to JSON with per-stage outcome, traceback entries and a crash message. Install and run:

```powershell
python -m pip install pytest-json-report
python -m pytest --json-report --json-report-file=red-1.json path\to\test_prooffix_repro.py
```

The report contains a `tests` array. For the intended test node, inspect `call.outcome`, `call.crash.message`, and `call.traceback`. A failure exception type can be read from the last traceback entry's `message` (often `ValueError` or `ValueError: details`); the innermost source frame/function can be inferred from traceback sequence and source context. The sample report demonstrates entries like `{"message":"in foo"}` followed by `{"message":"TypeError"}`. Sources: [pytest-json-report README](https://github.com/numirias/pytest-json-report/blob/master/README.md), [sample report](https://github.com/numirias/pytest-json-report/blob/master/sample_report.json).

For the red gate, run the same generated test three independent times, each to a distinct report file, and require all three intended test calls to fail with the target exception and target function. Keep collection/setup errors, skips, xfails, timeouts, and assertion-only failures out of the pass condition. Pytest's normal traceback output and `pytest.raises()` behavior are documented at [pytest output guide](https://docs.pytest.org/en/stable/how-to/output.html) and [pytest API reference](https://docs.pytest.org/en/stable/reference/reference.html).

**UNVERIFIED:** JSON-report traceback frames do not document a stable dedicated `function_name` or `exception_type` field. They are textual traceback messages; parse cautiously and fail closed when ambiguous. For a robust workshop fallback, insert a tiny pytest plugin via `-p`/`conftest.py` to capture exception objects and `traceback.extract_tb`, but that is extra code and should not be built in a three-hour MVP unless needed. Also, proving the same exception in the same function requires a declared target frame/function from the input trace and a well-defined matching rule; JSON alone cannot semantically validate that mapping.

## 3. Confirm only allowed files changed

Capture the base commit before Codex runs, then inspect a NUL-delimited changed-path list against an explicit allowlist. Git supports porcelain status for scripts and diff name-only/path formats; sources: [git status](https://git-scm.com/docs/git-status), [git diff](https://git-scm.com/docs/git-diff).

```powershell
$base = git rev-parse HEAD
# After generated test and patch are complete:
git status --porcelain=v1 --untracked-files=all
git diff --name-only $base
git diff --cached --name-only $base
git diff --check $base
```

Allow only the exact generated test path plus permitted source paths; reject unexpected paths, renames, deletions, submodule changes, and pre-existing dirty files. Git's ordinary `git diff <base>` does not include untracked files, so include `git status --porcelain --untracked-files=all` or `git ls-files --others --exclude-standard`. Compare the test file's content hash immediately before and after the patch stage to enforce “test file unchanged.”

**UNVERIFIED:** no single built-in Git command implements an arbitrary allowlist policy; the harness must compare returned paths itself. For reliable isolation in a workshop, refuse dirty checkouts or create a fresh temporary clone/worktree so existing user changes cannot be confused with agent changes.

## 4. GitHub CLI flow

These commands assume `gh auth login` has already completed and the account can push to the source branch. GitHub documents clone and PR creation; Git's push command uploads the branch. Sources: [GitHub CLI quickstart](https://docs.github.com/en/github-cli/github-cli/quickstart), [gh pr create manual](https://cli.github.com/manual/gh_pr_create), [Git push docs](https://git-scm.com/docs/git-push).

```powershell
gh repo clone OWNER/REPO
Set-Location REPO
git switch -c prooffix/fix-short-description
# make accepted edits, then:
git add -- path\to\test_prooffix_repro.py path\to\allowed\source.py
git commit -m "Fix reproduced exception"
git push --set-upstream origin prooffix/fix-short-description
gh pr create --base main --head prooffix/fix-short-description `
  --title "Fix reproduced exception" `
  --body "Adds a regression test for the reported traceback and fixes the underlying bug."
```

`gh repo clone OWNER/REPO` is the documented clone form. `git push --set-upstream origin BRANCH` publishes the branch and configures tracking. `gh pr create --base BASE --head HEAD --title TITLE --body BODY` opens the PR. Replace `main` with the repository default branch when needed. For a fork, use `--head USER:BRANCH`; PR creation may be unavailable if permissions or branch protection prevent it. [gh pr create manual](https://cli.github.com/manual/gh_pr_create), [GitHub PR docs](https://docs.github.com/en/pull-requests/how-tos/create-pull-requests/creating-a-pull-request).

## 5. Existing automatic repair tools

| Tool | What it does | Failing regression test first? | Link |
|---|---|---|---|
| SWE-agent | Agent interface for resolving a GitHub issue; explores, edits and runs repository commands, typically produces a patch. | **No documented guarantee** it first writes a failing regression test. | [SWE-agent](https://github.com/SWE-agent/SWE-agent) |
| OpenHands issue resolver | Agent attempts to resolve GitHub issues and can create a draft PR or push a branch. | **No documented guarantee** of test-first red proof. | [OpenHands resolver](https://github.com/AI-App/All-Hands-AI.OpenHands/blob/main/openhands/resolver/README.md) |
| Aider | Pair-programming CLI that edits files and can run lint/test commands after edits, then respond to failures. | **No**; auto-test is post-edit feedback, not a proof-first contract. | [Aider linting and testing](https://aider.chat/docs/usage/lint-test.html) |
| RepairAgent (research system) | Autonomous LLM program-repair agent gathers code context, proposes patches, executes tests and iterates. | **Not established** by its paper abstract as a required failing-test-first workflow. | [RepairAgent paper](https://arxiv.org/abs/2403.17134) |

The distinction matters: running tests during repair is not the same as independently demonstrating the reported defect with a new failing test before changing production code. Sources: [SWE-agent](https://github.com/SWE-agent/SWE-agent), [OpenHands resolver](https://github.com/AI-App/All-Hands-AI.OpenHands/blob/main/openhands/resolver/README.md), [Aider testing docs](https://aider.chat/docs/usage/lint-test.html), [RepairAgent paper](https://arxiv.org/abs/2403.17134).

## 6. Five likely workshop failures and quick fixes

| Likely failure | Quick fix |
|---|---|
| Codex CLI missing, unauthenticated, or blocked by Windows sandbox setup. | Before the workshop, run `codex --version`, `codex exec --help`, and one harmless read-only prompt; confirm sign-in and sandbox policy. Sources: [Codex CLI overview](https://developers.openai.com/codex/cli), [CLI reference](https://developers.openai.com/codex/cli/reference). |
| Pytest environment/dependencies make the original traceback unreproducible. | Run tests using the repository's own documented environment/setup first; if import/config/setup fails, stop and report “could not reproduce” rather than treating it as a red result. [pytest output guide](https://docs.pytest.org/en/stable/how-to/output.html). |
| Generated test fails for the wrong reason or JSON traceback parsing is ambiguous. | Gate on intended test node, `call` stage, expected exception text, and a matching application frame; otherwise report and stop. The JSON report has stage-based data but textual frames. [pytest-json-report report schema](https://pypi.org/project/pytest-json-report/). |
| Codex edits the regression test or touches unrelated files. | Hash the test file before/after patching; compare all changed paths against a strict allowlist; reject the run without committing on any mismatch. [git status](https://git-scm.com/docs/git-status), [git diff](https://git-scm.com/docs/git-diff). |
| Push/PR fails due to auth, fork permissions, default branch, or branch protection. | Check `gh auth status`, repository default branch and push permission before running; use a fork/head syntax when appropriate, otherwise save the validated patch/report locally. [GitHub CLI quickstart](https://docs.github.com/en/github-cli/github-cli/quickstart), [PR creation docs](https://docs.github.com/en/pull-requests/how-tos/create-pull-requests/creating-a-pull-request). |

## Simplest recommended design (10 lines)

1. Require a clean checkout; clone with `gh repo clone` and create a unique branch.
2. Parse the traceback for exception and target application function; stop if ambiguous.
3. Ask `codex exec` to create only one focused pytest regression test.
4. Run that test three times with JSON reports; require identical target failure all three times.
5. If any red check fails, save a report and do not patch or open a PR.
6. Hash the passing red test; ask Codex to patch production code only.
7. Enforce allowed changed paths and unchanged test hash.
8. Run regression test and full suite; require both green.
9. Commit only allowlisted files, push the branch, then create a PR with `gh`.
10. On any uncertain parse, environment failure, unexpected file, or API failure, write a report instead.
