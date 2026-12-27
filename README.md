# ProofFix

**Bug fixes that prove themselves before you merge.**

Give ProofFix a Python stack trace. It reproduces the bug as a failing test, patches the code, and opens a pull request only when every test passes. If it can't prove the fix, it says so and opens nothing.

```powershell
.\prooffix.cmd run trace.txt --repo owner/name
```

## How it works

1. **Read the error.** Find the exception, file and function in the stack trace.
2. **Write a failing test.** Codex writes one test, in an isolated clone.
3. **Red gate.** The test must raise the same exception, in the same function, 3 runs out of 3.
4. **Patch the code.** Codex edits application code only. Tests are locked.
5. **Green gate.** The new test and the full suite must pass on a clean checkout.
6. **Open the pull request**, with the root cause and both results. A person decides whether to merge.

Codex writes the test and the patch, but ProofFix runs the tests and makes the decision.

## Set up

You need Python 3.11+, Git, [GitHub CLI](https://cli.github.com) and Codex.

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install pytest
gh auth login
```

ProofFix finds Codex on your PATH or inside the Windows desktop app. Set `PROOFFIX_CODEX` to use another copy. `prooffix.cmd` uses the model `gpt-6-luna` unless you pass `--model` or set `PROOFFIX_MODEL`.

## Try the demo

The demo is a small orders app with three planted bugs. The fourth trace is from an older version, so it can't be proved.

```powershell
.\.venv\Scripts\python demo\create_repo.py
.\prooffix.cmd run demo\orders-app\traces\bug1.txt --repo .prooffix\orders-app
.\prooffix.cmd run demo\orders-app\traces\bug4_already_fixed.txt --repo .prooffix\orders-app
```

With a local folder, ProofFix proves the fix but doesn't open a pull request.

## Results

One recorded run of each trace with Codex, on 27 December 2026:

| Trace | Red gate | Green gate | Result |
|---|---|---|---|
| `bug1`: average of no orders | Passed | Passed | Fixed |
| `bug2`: customer with no address | Passed | Passed | Fixed |
| `bug3`: quantity of "two" | Passed | Passed | Fixed |
| `bug4`: already fixed | Rejected 3 times | Not reached | Correctly refused |

See [a pull request ProofFix opened](https://github.com/Jbansal2/orders-app/pull/1) for `bug1`.

These are small planted bugs, not a benchmark.

## Options

| Option | Meaning |
|---|---|
| `--repo` | GitHub `owner/name`, or a local Git folder |
| `--no-pr` | Prove the fix without opening a pull request |
| `--attempts` | Tries for the test and for the patch, 1 to 5 (default 3) |
| `--python` | Python that has the project's dependencies and pytest |
| `--model` | Codex model to use |

Exit codes: `0` proved, `1` setup problem, `2` wrong input, `3` could not prove.

## Limits

- Python projects that use pytest. The existing tests must pass before it starts.
- **It runs the project's code on your computer.** Use it only on repositories you trust.
- The stack trace is sent to Codex. Remove customer data and secrets first.
- A passing test only proves what it checks, so review every pull request.

## Run the tests

```powershell
.\.venv\Scripts\python -m pytest
```

The [landing page](https://jbansal2.github.io/prooffix/) is `site/index.html`.
