"""Config-driven resume command building for lemon backends."""

import shlex
from pathlib import Path

from .config import Config
from .harness import resume_lines
from .resume_directory import surviving_directory


def _resolve_template(config: Config, channel: str) -> str:
    resumed = resume_lines.of(channel)
    bc = config.backends.get(resumed.name)
    return (bc.resume_command if bc else "") or resumed.command


def has_resume_command(config: Config, channel: str) -> bool:
    return bool(_resolve_template(config, channel))


def build_resume_command(
    config: Config, channel: str, metadata: dict[str, str]
) -> tuple[str, list[str]] | None:
    """Build (cwd, argv) for resuming a session from its notification.

    Uses the configured resume_command template for the backend, falling
    back to built-in defaults for known backends. The template is formatted
    with all metadata values as keyword arguments, then shlex-split into argv.

    Returns None if there's no cwd in metadata or no resume_command
    configured (or defaulted) for the backend.
    """
    cwd = metadata.get("cwd")
    if not cwd:
        return None

    template = _resolve_template(config, channel)
    if not template:
        return None

    try:
        cmd = template.format_map(metadata)
    except KeyError:
        return None

    argv = shlex.split(cmd)
    if not argv:
        return None

    resumed = resume_lines.of(channel)
    if not Path(cwd).is_dir():
        if not resumed.outlives_directory:
            return None

        cwd = surviving_directory(cwd)

    return resumed.in_directory(cwd, argv)
