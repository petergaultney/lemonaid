"""A surviving directory for a conversation whose original directory is gone."""

from pathlib import Path


def surviving_directory(cwd: str) -> str:
    path = Path(cwd).expanduser().absolute()
    return str(next(candidate for candidate in (path, *path.parents) if candidate.is_dir()))
