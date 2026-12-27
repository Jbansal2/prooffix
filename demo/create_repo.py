"""Copy the demo orders app into its own Git repository.

Usage: python demo/create_repo.py [TARGET_FOLDER]
"""

import shutil
import subprocess
import sys
from pathlib import Path

source = Path(__file__).parent / "orders-app"
target = Path(sys.argv[1] if len(sys.argv) > 1 else ".prooffix/orders-app").resolve()
if target.exists():
    raise SystemExit(f"{target} already exists. Choose another folder.")
shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
for command in (["init", "-q", "-b", "main"], ["add", "."], ["commit", "-q", "-m", "Add orders app"]):
    subprocess.run(["git", *command], cwd=target, check=True)
print(f"Demo repository ready: {target}")
