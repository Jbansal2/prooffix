"""Create isolated repository workspaces for a ProofFix run."""

from __future__ import annotations

import re
import subprocess
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


class RepositorySetupError(Exception):
    """An actionable failure while preparing a GitHub checkout."""


@dataclass(frozen=True)
class PreparedRepository:
    path: Path
    branch: str


def run_command(command: list[str], *, cwd: Path | None = None, strip: bool = True) -> str:
    try:
        result = subprocess.run(
            command,
            cwd=cwd,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RepositorySetupError(
            f"Required command '{command[0]}' was not found. Install it and make sure it is on PATH."
        ) from exc
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise RepositorySetupError(
            f"Command failed ({result.returncode}): {' '.join(command)}"
            + (f"\n{detail}" if detail else "")
        )
    return result.stdout.strip() if strip else result.stdout


def is_local_repository(repository: str) -> bool:
    return (Path(repository).expanduser() / ".git").exists()


def prepare_repository(repository: str, workspace_root: Path) -> PreparedRepository:
    """Clone a repo into a new run directory, require a clean tree, and branch."""
    local = Path(repository).expanduser()
    is_local = is_local_repository(repository)
    safe_repo = local.resolve().name if is_local else repository.replace("/", "-")
    safe_repo = re.sub(r"[^A-Za-z0-9_.-]+", "-", safe_repo)
    run_id = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}"
    branch = f"prooffix/{run_id}"

    root = workspace_root.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    checkout = root / f"{safe_repo}-{run_id}"

    if is_local:
        run_command(["git", "clone", "--quiet", "--no-hardlinks", str(local.resolve()), str(checkout)])
    else:
        run_command(["gh", "repo", "clone", repository, str(checkout)])

    status = run_command(["git", "status", "--porcelain=v1", "--untracked-files=all"], cwd=checkout)
    if status:
        raise RepositorySetupError(
            f"Fresh clone is unexpectedly dirty; refusing to continue. Checkout: {checkout}\n{status}"
        )

    run_command(["git", "switch", "--create", branch], cwd=checkout)
    actual_branch = run_command(["git", "branch", "--show-current"], cwd=checkout)
    if actual_branch != branch:
        raise RepositorySetupError(
            f"Expected branch '{branch}', but Git reports '{actual_branch}'. Checkout: {checkout}"
        )

    return PreparedRepository(path=checkout, branch=branch)
