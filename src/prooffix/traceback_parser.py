"""Parse Python traceback text and map its innermost project frame."""

from __future__ import annotations

import re
import textwrap
from dataclasses import asdict, dataclass
from pathlib import Path


_FRAME_RE = re.compile(
    r'^\s*File\s+["\'](?P<path>.+?)["\'],\s+line\s+(?P<line>\d+),\s+in\s+(?P<function>.+?)\s*$'
)
_EXCEPTION_RE = re.compile(r"^(?P<type>[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)(?::(?:\s|$)|$)")


@dataclass(frozen=True)
class TraceFrame:
    path: str
    line: int
    function: str
    repository_path: str | None


@dataclass(frozen=True)
class TraceAnalysis:
    exception_type: str | None
    frames: tuple[TraceFrame, ...]
    target: TraceFrame | None
    reason: str | None

    @property
    def reproducible_target_found(self) -> bool:
        return self.exception_type is not None and self.target is not None and self.reason is None

    def to_dict(self) -> dict[str, object]:
        return {
            "exception_type": self.exception_type,
            "frames": [asdict(frame) for frame in self.frames],
            "target": asdict(self.target) if self.target else None,
            "reason": self.reason,
        }


def _map_frame_to_repo(frame_path: str, repository_root: Path) -> Path | None:
    normalized = frame_path.replace("\\", "/")
    raw_parts = [part for part in normalized.split("/") if part and not part.endswith(":")]
    if not raw_parts or raw_parts[0] == "<frozen importlib._bootstrap>":
        return None

    root = repository_root.resolve()
    is_absolute = normalized.startswith("/") or bool(re.match(r"^[A-Za-z]:/", normalized))
    if not is_absolute:
        candidate = (root / Path(*raw_parts)).resolve()
        return candidate if candidate.is_file() and candidate.is_relative_to(root) else None

    # Trace paths often refer to the checkout's old machine path. Match the
    # longest repository-relative suffix, requiring at least a directory and filename.
    for start in range(0, max(0, len(raw_parts) - 1)):
        candidate = (root / Path(*raw_parts[start:])).resolve()
        if candidate.is_file() and candidate.is_relative_to(root):
            return candidate
    return None


def parse_traceback(trace_text: str, repository_root: Path) -> TraceAnalysis:
    frames: list[TraceFrame] = []
    exception_type: str | None = None

    for line in textwrap.dedent(trace_text).splitlines():
        # In a chained traceback the last block is the error that escaped.
        if line.startswith("Traceback (most recent call last)"):
            frames, exception_type = [], None
            continue
        match = _FRAME_RE.match(line)
        if match:
            source_path = match.group("path")
            mapped = _map_frame_to_repo(source_path, repository_root)
            frames.append(
                TraceFrame(
                    path=source_path,
                    line=int(match.group("line")),
                    function=match.group("function"),
                    repository_path=mapped.relative_to(repository_root.resolve()).as_posix() if mapped else None,
                )
            )

        # The exception is the first unindented line after the frames; anything
        # later is log output or the rest of a multi-line message.
        exception_match = _EXCEPTION_RE.match(line.rstrip())
        if exception_match and frames and exception_type is None:
            exception_type = exception_match.group("type")

    if not exception_type:
        return TraceAnalysis(None, tuple(frames), None, "Could not identify a Python exception type in the trace.")

    project_frames = [frame for frame in frames if frame.repository_path]
    if not project_frames:
        return TraceAnalysis(
            exception_type,
            tuple(frames),
            None,
            "No traceback frame could be mapped to a file in the cloned repository.",
        )

    target = project_frames[-1]
    if target.function.startswith("<"):
        return TraceAnalysis(
            exception_type,
            tuple(frames),
            None,
            "The innermost repository frame is not a named function; target selection is ambiguous.",
        )

    return TraceAnalysis(exception_type, tuple(frames), target, None)
