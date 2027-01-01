"""A Claude lemon's conversation, from its session transcript."""

import re
from collections import abc
from pathlib import Path

from . import entry


def _blocks(content: object) -> abc.Iterator[dict]:
    if isinstance(content, str):
        yield {"type": "text", "text": content}
    elif isinstance(content, list):
        yield from (block for block in content if isinstance(block, dict))


_MESSAGE = r"<command-message>.*?</command-message>"
_NAME = r"<command-name>(?P<{}>.*?)</command-name>"
_SLASH_COMMAND = re.compile(
    rf"\s*(?:{_MESSAGE}\s*{_NAME.format('first')}|{_NAME.format('last')}\s*{_MESSAGE})"
    r"(?:\s*<command-args>(?P<args>.*?)</command-args>)?\s*",
    re.DOTALL,
)


def _slash_command(text: str) -> str:
    """A slash command is recorded as tagged text naming it twice, in either order; show it as typed."""
    return _SLASH_COMMAND.sub(
        lambda m: f"{(m['first'] or m['last'] or '').strip()} {(m['args'] or '').strip()}".strip(),
        text,
    ).strip()


def _tool(block: dict) -> str:
    given = block.get("input") or {}
    detail = given.get("command") or given.get("file_path") or given.get("description") or ""
    return entry.one_line(
        f"{block.get('name', 'tool')}: {detail}" if detail else block.get("name", "tool")
    )


def _delivered(records: abc.Iterable[dict]) -> set[str]:
    """The ids of the `SendUserFile` calls whose results say the files reached the user."""
    return {
        str(block.get("tool_use_id"))
        for record in records
        if record.get("type") == "user"
        for block in _blocks((record.get("message") or {}).get("content"))
        if block.get("type") == "tool_result"
        and not block.get("is_error")
        and "delivered to user" in str(block.get("content"))
    }


def _sent_files(block: dict, at: str) -> entry.Entry:
    """Only absolute paths: a relative one means nothing outside the sending session."""
    given = block.get("input") or {}
    files = given.get("files")
    return entry.Entry(
        entry.LEMON,
        str(given.get("caption") or ""),
        at,
        given=tuple(each for each in files if isinstance(each, str) and each.startswith("/"))
        if isinstance(files, list)
        else (),
        call=str(block.get("id") or ""),
    )


def _entries(record: dict, delivered: abc.Container[str]) -> abc.Iterator[entry.Entry]:
    message = record.get("message") or {}
    at = str(record.get("timestamp") or "")
    if record.get("type") == "assistant":
        for block in _blocks(message.get("content")):
            if block.get("type") == "text" and block.get("text", "").strip():
                yield entry.Entry(entry.LEMON, block["text"], at)
            elif (
                block.get("type") == "tool_use"
                and block.get("name") == "SendUserFile"
                and block.get("id") in delivered
            ):
                yield _sent_files(block, at)
            elif block.get("type") == "tool_use":
                yield entry.Entry(entry.TOOL, _tool(block), at)
        return

    if record.get("isCompactSummary"):
        text = "\n".join(
            block.get("text", "")
            for block in _blocks(message.get("content"))
            if block.get("type") == "text"
        ).strip()
        if text:
            yield entry.Entry(entry.COMPACTED, text, at)
        return

    queued = record.get("attachment")
    if record.get("type") == "attachment" and isinstance(queued, dict):
        # a message typed while the lemon was working is recorded only as this attachment
        prompt = queued.get("prompt")
        origin = queued.get("origin")
        if (
            queued.get("type") == "queued_command"
            and isinstance(prompt, str)
            and isinstance(origin, dict)
            and origin.get("kind") == "human"
            and prompt.strip()
        ):
            yield entry.Entry(entry.USER, _slash_command(prompt.strip()), at)
        return

    origin = record.get("origin") or {}
    kind = origin.get("kind") if isinstance(origin, dict) else None
    if record.get("type") != "user" or (
        record.get("isMeta") and kind != "peer"
    ):  # peer mail is meta
        return

    text = "\n".join(
        block.get("text", "")
        for block in _blocks(message.get("content"))
        if block.get("type") == "text"
    ).strip()
    text = _slash_command(text)
    if not text:  # tool results come back as user records
        return

    if kind == "human":
        yield entry.Entry(entry.USER, text, at)
    else:
        yield entry.Entry(
            entry.OTHER,
            str(origin.get("body") or text) if kind == "peer" else text,
            at,
            str(origin.get("name") or kind or ""),
        )


def read(transcript: Path, limit: int) -> list[entry.Entry]:
    """The transcript's newest *limit* messages and the tool calls among them, oldest first."""

    def entries_of(records: abc.Iterable[dict]) -> abc.Iterator[entry.Entry]:
        kept = list(records)
        delivered = _delivered(kept)
        return (each for record in kept for each in _entries(record, delivered))

    return entry.read_tail(transcript, entries_of, limit)
