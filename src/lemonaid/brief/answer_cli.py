"""`brief answer`: a lemon's answer to a question its user asked from the brief view."""

import argparse
import sys

from . import command, qa, verbs_cli


def _number(value: str) -> int:
    return int(value.strip().lower().removeprefix("q"))


def _cmd(args: argparse.Namespace) -> None:
    text = sys.stdin.read() if args.markdown == "-" else args.markdown
    verbs_cli.edited(args, lambda brief: qa.answered(brief, args.number, text))


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = command.parser(
        subparsers, "answer", f"Answer a question your user asked, in the brief's `## {qa.HEADING}`"
    )
    parser.add_argument("number", type=_number, help="The question's number, such as 3 or Q3")
    parser.add_argument("markdown", help="The answer; - reads it from stdin")
    parser.set_defaults(func=_cmd)
