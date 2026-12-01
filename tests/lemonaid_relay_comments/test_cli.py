"""The Relay plugin as lemonaid runs it: a process serving requests on stdin and stdout."""

import io
import subprocess
import sys
import time

from lemonaid_relay_comments import cli, threads

_DOC = 'Intro {==the claim==}{{author="Sam">>is this\ntrue?<<}} and {{author="Mo (Author)">>noted<<}}\n'


def _request(operation: str, names: tuple[str, ...] = (), text: str = _DOC) -> bytes:
    body = text.encode()
    return (
        f"{operation} /doc.md\n".encode()
        + b"".join(f"name {n}\n".encode() for n in names)
        + f"text {len(body)}\n".encode()
        + body
    )


def _serve(*requests: bytes) -> bytes:
    out = io.BytesIO()
    cli.serve(io.BytesIO(b"".join(requests)), out)
    return out.getvalue()


def _answer(result: str) -> bytes:
    return f"ok {len(result.encode())}\n{result}".encode()


def test_it_says_hello_then_answers_each_request_in_turn():
    asked, answered = threads.threads(_DOC)

    assert _serve(_request("body"), _request("threads", ("Mo (Author)", "Mo"))) == (
        b"lemonaid-doc-plugin 1\n"
        + _answer("Intro the claim and \n")
        + _answer(
            f"{cli._NOTE}\n"
            f"thread {threads.key(asked)}\n"
            "last Sam\n"
            "waiting\n"
            "gist Sam: is this true?\n"
            "text Highlighted text (line 1):\n"
            "text > the claim\n"
            "text Sam:\n"
            "text is this\n"
            "text true?\n"
            f"text reply: lemonaid relay-comments reply /doc.md {threads.key(asked)}\n"
            "span 9 18\n"
            "comment Sam\n"
            "body is this\n"
            "body true?\n"
            f"thread {threads.key(answered)}\n"
            "last Mo (Author)\n"
            "gist Mo (Author): noted\n"
            "text Line the comment is attached to (line 2):\n"
            "text > Intro the claim and\n"
            "text Mo (Author):\n"
            "text noted\n"
            f"text reply: lemonaid relay-comments reply /doc.md {threads.key(answered)}\n"
            "comment Mo (Author)\n"
            "body noted\n"
        )
    )


def test_a_highlights_span_is_the_text_it_highlights():
    [start, end] = next(
        line.split()[1:]
        for line in cli.answer("threads", "/doc.md", _DOC, set()).split("\n")
        if line.startswith("span ")
    )

    assert _DOC[int(start) : int(end)] == "the claim"


def test_a_comment_heavy_document_is_answered_well_within_the_hosts_10_second_limit():
    text = "".join('Line {==w==}{{author="Sam">>q<<}}\n' for _ in range(5000))
    started = time.monotonic()

    assert cli.answer("threads", "/doc.md", text, {"Mo"}).count("\nthread ") == 5000
    assert time.monotonic() - started < 3


def test_an_unknown_operation_is_an_error_and_the_next_request_still_answers():
    served = _serve(_request("explain"), _request("body", text="plain"))

    assert served == b"lemonaid-doc-plugin 1\nerror unknown operation explain\n" + _answer("plain")


def test_a_comment_request_is_read_whole_and_answered_unknown():
    comment = b"comment /doc.md\nauthor Ada\nstart 0\nend 5\nat 2026-12-17T20:00:00Z\nbody hi\n"

    served = _serve(comment + b"text 5\nIntro", _request("body", text="plain"))

    assert served == b"lemonaid-doc-plugin 1\nerror unknown operation comment\n" + _answer("plain")


def test_the_installed_command_exits_when_stdin_closes():
    done = subprocess.run(
        [sys.executable, "-m", "lemonaid_relay_comments"],
        input=_request("body", text='a {{author="S">>x<<}} b'),
        capture_output=True,
        timeout=10,
        check=True,
    )
    assert done.stdout == b"lemonaid-doc-plugin 1\n" + _answer("a  b")
