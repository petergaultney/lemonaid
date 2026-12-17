"""`lemonaid for-lemons`: print the guide for automated callers.

An agent reaches lemonaid through the CLI and has no reason to know where a
markdown file lives in a checkout it may not be sitting in. The same guide humans
read in `docs/` is installed alongside the package, so one command gets it
whatever the install looks like.
"""

import argparse
import re
import sys
from collections import abc
from pathlib import Path

from .config import load_config
from .for_lemons_topics import AUTO_READ, SETUP, TOPICS, Topic, index, topic_text

_INSTALLED = Path(__file__).parent / "docs"
# An editable install points at the source tree, where docs/ is a sibling of src/.
_IN_CHECKOUT = Path(__file__).parent.parent.parent / "docs"


def guide_path(name: str = "for-lemons.md") -> Path | None:
    return next(
        (docs / name for docs in (_INSTALLED, _IN_CHECKOUT) if (docs / name).is_file()), None
    )


def auto_read_section(patterns: abc.Sequence[re.Pattern[str]]) -> str:
    """This machine's `[inbox] auto_read` patterns, for lemons deciding how to end a turn."""
    if not patterns:
        return (
            "\n## Auto-read on this machine\n\n"
            "No `[inbox] auto_read` patterns are configured, so every finished turn "
            "marks its session unread.\n"
        )

    return "\n".join(
        [
            "",
            "## Auto-read on this machine",
            "",
            "A finished turn whose final message matches one of these regexes, from its "
            "start, leaves your session read instead of unread. Begin the final message "
            "with a match only when the user has nothing to look at.",
            "",
            *(f"- `{pattern.pattern}`" for pattern in patterns),
            "",
        ]
    )


_INDEX_HEADER = """\
How to drive lemonaid, by topic. Find what you want to do, then read that topic:
  lemonaid for-lemons <topic>   one topic
  lemonaid for-lemons --all     the whole guide, which is long; --path prints where its file is
  lemonaid <command> --help     a command's options

"""


def _read_guide(name: str = "for-lemons.md") -> tuple[Path, str]:
    path = guide_path(name)
    if path is None:
        print(
            f"The {Path(name).stem} guide is not installed. It lives at docs/{name} "
            "in the lemonaid repository.",
            file=sys.stderr,
        )
        sys.exit(1)

    return path, path.read_text()


def _auto_read_here() -> str:
    return auto_read_section(load_config().inbox.auto_read)


def _topic_here(topic: Topic) -> str:
    if topic == AUTO_READ:
        return _auto_read_here().lstrip()

    if topic == SETUP:
        return _read_guide("setup.md")[1]

    return topic_text(_read_guide()[1], topic)


def cmd_for_lemons(args: argparse.Namespace) -> None:
    """Print the guide's index, one topic, or all of it."""
    if args.topic:
        topic = next((t for t in TOPICS if t.name == args.topic), None)
        if topic is None:
            print(
                f"No topic {args.topic!r}. The topics are:\n{index(TOPICS)}",
                file=sys.stderr,
                end="",
            )
            sys.exit(1)

        print(_topic_here(topic), end="")
        return

    path, guide = _read_guide()
    if args.path:
        print(path)
        return

    if args.all:
        print(guide + _auto_read_here(), end="")
        return

    print(_INDEX_HEADER + index(TOPICS), end="")


def setup_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "for-lemons",
        help="The guide for lemons and other automated callers: an index, or one topic",
        description="What an agent needs to drive lemonaid, beyond each command's --help. "
        "With no topic, prints an index saying when to read each one; --all prints the whole "
        "guide. Read the topic that fits before scripting against lemonaid.",
    )
    what = parser.add_mutually_exclusive_group()
    what.add_argument("topic", nargs="?", help="A topic from the index, such as graft or toss")
    what.add_argument("--all", action="store_true", help="Print the whole guide")
    what.add_argument(
        "--path", action="store_true", help="Print the guide's location instead of its contents"
    )
    parser.set_defaults(func=cmd_for_lemons)
