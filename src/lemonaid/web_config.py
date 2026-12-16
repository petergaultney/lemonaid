"""The `[web]` table: keys in the grove's pages in a browser (`lemonaid stand serve`).

Keys are named as a browser's `KeyboardEvent.key` names them, or `C-` and a letter for one with
Control, or `Space`, or `prefix` for the prefix key again.
"""

import sys
import urllib.parse
from collections import abc
from dataclasses import dataclass, field

PAGE_CDNS = ("https://cdn.jsdelivr.net", "https://cdnjs.cloudflare.com", "https://unpkg.com")


@dataclass(frozen=True)
class WebConfig:
    prefix: str = "`"  # pressed first, as tmux's prefix is
    home: str = "prefix"  # after the prefix: back to the grove
    literal: str = "h"  # after the prefix: type the prefix itself
    brief: str = "b"  # after the prefix: focus a lemon's brief
    page_cdns: tuple[str, ...] = PAGE_CDNS  # where a lemon's page may load scripts and styles
    reader_name: str = ""  # the owner's name on page comments
    only_me: bool = False  # nobody else can reach the stand, so every comment is the owner's
    comment_instructions: abc.Mapping[str, str] = field(default_factory=dict)


def _key(name: str, raw: object, default: str) -> str:
    if isinstance(raw, str) and raw.strip():
        return raw.strip()

    print(f"Warning: [web] {name} must be a key name, such as ` or Space", file=sys.stderr)
    return default


def _origin(raw: object) -> str:
    """*raw* as an `https://host` origin, or "" if it isn't one."""
    parts = urllib.parse.urlsplit(raw.strip().rstrip("/")) if isinstance(raw, str) else None
    if parts and parts.scheme == "https" and parts.hostname and not (parts.path or parts.query):
        return f"https://{parts.netloc}"

    return ""


def _cdns(raw: object) -> tuple[str, ...]:
    found = [_origin(each) for each in raw] if isinstance(raw, list) else [""]
    if all(found):
        return tuple(found)

    print("Warning: [web] page_cdns must be a list of https://host origins", file=sys.stderr)
    return tuple(each for each in found if each)


def _instructions(raw: object) -> dict[str, str]:
    if isinstance(raw, dict) and all(isinstance(text, str) for text in raw.values()):
        return {name: text for name, text in raw.items() if text.strip()}

    print("Warning: [web.comment_instructions] must hold texts by name", file=sys.stderr)
    return {}


def _reader_name(raw: object) -> str:
    if isinstance(raw, str):
        return raw.strip()

    print("Warning: [web] reader_name must be a name", file=sys.stderr)
    return ""


def _only_me(raw: object) -> bool:
    if isinstance(raw, bool):
        return raw

    print("Warning: [web] only_me must be true or false", file=sys.stderr)
    return False


def parse(data: dict) -> WebConfig:
    return WebConfig(
        *(
            _key(name, data.get(name, default), default)
            for name, default in (
                ("prefix", WebConfig.prefix),
                ("home", WebConfig.home),
                ("literal", WebConfig.literal),
                ("brief", WebConfig.brief),
            )
        ),
        _cdns(data.get("page_cdns", list(PAGE_CDNS))),
        _reader_name(data.get("reader_name", "")),
        _only_me(data.get("only_me", False)),
        _instructions(data.get("comment_instructions", {})),
    )
