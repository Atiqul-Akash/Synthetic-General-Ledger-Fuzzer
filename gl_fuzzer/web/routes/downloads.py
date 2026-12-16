"""Safe static asset & export download path resolution."""

from __future__ import annotations

from pathlib import Path


def resolve_safe_path(base_dir: Path, requested_name: str) -> Path | None:
    if not requested_name or "/" in requested_name or "\\" in requested_name or ".." in requested_name:
        return None
    candidate = (base_dir / requested_name).resolve()
    if not str(candidate).startswith(str(base_dir.resolve())) or not candidate.is_file():
        return None
    return candidate
