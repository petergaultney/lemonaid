"""Where the scratch pane goes and how big it is, when nothing says otherwise."""

from ...config import TmuxSessionConfig
from . import scratch


def size(config: TmuxSessionConfig, position: str, override: str | None = None) -> str:
    """*override*, else the size saved for *position* (what the follow hook uses, so a pane shown at
    one size and rejoined at another doesn't jump), else the configured one."""
    return (
        override
        or scratch.saved_size(position)
        or (config.scratch_width if position == "left" else config.scratch_height)
    )
