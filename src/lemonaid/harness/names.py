"""Names for harnesses lemonaid has no package for, which a harness's own plugin passes."""

import argparse
import re

PATTERN = r"[a-z][a-z0-9-]*"


def checked(value: str) -> str:
    """An argparse `type` that accepts a harness name."""
    if not re.fullmatch(PATTERN, value):
        raise argparse.ArgumentTypeError(f"{value!r} is not a harness name: use {PATTERN}")

    return value
