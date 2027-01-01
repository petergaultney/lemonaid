from pathlib import Path

from .. import config


def program_name(program: str) -> str:
    """The harness *program* stands for if the config aliases its basename, else the basename."""
    name = Path(program).name

    return config.harness_aliases().get(name, name)
