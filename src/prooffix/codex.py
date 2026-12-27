"""Find and run the Codex CLI."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

TIMEOUT_SECONDS = 300
_SECRETS = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN")


class CodexError(Exception):
    """Codex could not be started or did not finish."""


@dataclass(frozen=True)
class CodexResult:
    message: str
    event_log: Path


def clean_env(**extra: str) -> dict[str, str]:
    """The current environment without GitHub tokens."""
    return {**{k: v for k, v in os.environ.items() if k.upper() not in _SECRETS}, **extra}


def find_codex() -> str:
    """Use PROOFFIX_CODEX, then PATH, then the copy inside the Windows desktop app."""
    chosen = os.environ.get("PROOFFIX_CODEX") or shutil.which("codex")
    if chosen:
        return chosen
    installed = Path(os.environ.get("LOCALAPPDATA", "")) / "OpenAI" / "Codex" / "bin"
    copies = sorted(installed.glob("*/codex.exe"), key=lambda p: p.stat().st_mtime, reverse=True)
    if copies:
        return str(copies[0])
    raise CodexError("Codex CLI was not found. Install it, or set PROOFFIX_CODEX to its full path.")


def _reason(stdout: str, stderr: str) -> str:
    """Pick the error message out of Codex's JSON events."""
    for line in reversed(stdout.splitlines()):
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "error":
            return str(event.get("message"))
    return (stderr or stdout)[-800:].strip()


def run_codex(prompt: str, checkout: Path, label: str) -> CodexResult:
    """Run one non-interactive Codex task that can only write inside the checkout."""
    final_message = checkout.parent / f"{checkout.name}-{label}-final.txt"
    event_log = checkout.parent / f"{checkout.name}-{label}-events.jsonl"
    command = [
        find_codex(), "exec", "--json", "--ephemeral",
        "--sandbox", "workspace-write",
        "--cd", str(checkout),
        "--output-last-message", str(final_message),
        "-",
    ]
    if os.environ.get("PROOFFIX_MODEL"):
        command[2:2] = ["--model", os.environ["PROOFFIX_MODEL"]]
    try:
        result = subprocess.run(
            command, input=prompt, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=TIMEOUT_SECONDS, env=clean_env(), check=False,
        )
    except OSError as exc:
        raise CodexError(f"Codex could not be started: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise CodexError(f"Codex did not finish within {TIMEOUT_SECONDS} seconds.") from exc
    event_log.write_text(result.stdout, encoding="utf-8")
    if result.returncode:
        raise CodexError(f"Codex could not run: {_reason(result.stdout, result.stderr)}\nLog: {event_log}")
    message = final_message.read_text(encoding="utf-8").strip() if final_message.is_file() else ""
    return CodexResult(message, event_log)
