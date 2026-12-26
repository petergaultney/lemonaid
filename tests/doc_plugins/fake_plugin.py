"""A document plugin with no lemonaid imports, for the tests: a comment is a whole line
`%% <author>: <text>`. Flags change it: --fail exits before saying hello, --crash exits
on its first request, --incomplete reports that some threads were not read, --note TEXT
adds a note, --notice sends a notice line after hello and before each answer, --hang
never answers, --deaf never reads a request, and --echo-env NAME answers every request with that variable's value.
Its `comment` puts `%% <author>: <body>` on a line of its own after the line the range starts on, or
at the end for a reply, and refuses a range outside the text. With --writes it also has
`write-comment`, which writes the comment into the file itself, and refuses when the file doesn't
hold the text it was sent; --write-then-exit exits after writing, without answering. With --resolves
its threads are `resolvable`, and a `comment` that `resolves` one ends its line with ` (resolved)`.
"""

import hashlib
import os
import sys
import time

flags = sys.argv[1:]
note = flags[flags.index("--note") + 1] if "--note" in flags else ""
if "--fail" in flags:
    print("fake plugin failed on purpose", file=sys.stderr)
    sys.exit(3)


def threads(text: str, names: set[str]) -> str:
    lines = []
    for line in text.split("\n"):
        if not line.startswith("%% "):
            continue

        rest = line[3:]
        author = rest.partition(":")[0]
        lines += [f"thread {key(rest)}", f"last {author}"]
        lines += [] if author in names else ["waiting"]
        lines.append(f"text {rest}")
        if "--resolves" in flags:
            lines.append("resolved" if rest.endswith(" (resolved)") else "resolvable")
    lines += [f"note {note}"] if note else []
    lines += ["incomplete"] if "--incomplete" in flags else []
    return "".join(f"{line}\n" for line in lines)


def key(rest: str) -> str:
    return f"fake-{hashlib.sha1(rest.encode()).hexdigest()[:12]}"


def resolved(text: str, thread: str) -> str:
    return "\n".join(
        f"{line} (resolved)" if line.startswith("%% ") and key(line[3:]) == thread else line
        for line in text.split("\n")
    )


def comment(text: str, fields: list[tuple[str, str]]) -> str:
    asked = dict(fields)
    if "resolves" in asked:
        return resolved(text, asked["resolves"])

    said = " ".join(value for name, value in fields if name == "body")
    line = f"%% {asked['author']}: {said}\n"
    if "re" in asked:
        return text + line

    start, end = int(asked["start"]), int(asked["end"])
    if not 0 <= start <= end <= len(text):
        raise ValueError(f"range {start}-{end} is not in the text")

    after = text.find("\n", start) + 1 or len(text)
    return text[:after] + line + text[after:]


def body(text: str) -> str:
    return "".join(line for line in text.splitlines(keepends=True) if not line.startswith("%% "))


stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
if "--deaf" in flags:
    stdout.write(b"lemonaid-doc-plugin 1\n")
    stdout.flush()
    time.sleep(60)
stdout.write(b"lemonaid-doc-plugin 1\n" + (b"ready hello\n" if "--notice" in flags else b""))
stdout.flush()
while first := stdin.readline():
    if "--crash" in flags:
        sys.exit(4)

    operation, _, path = first.decode().rstrip("\n").partition(" ")
    fields = []
    while (line := stdin.readline().decode()) and not line.startswith("text "):
        name, _, value = line.rstrip("\n").partition(" ")
        fields.append((name, value))
    if not line:
        break

    names = {value for name, value in fields if name == "name"}
    text = stdin.read(int(line.split()[1])).decode()
    if "--hang" in flags:
        continue

    if operation == "write-comment" and "--writes" in flags:
        asked = dict(fields)
        with open(path, encoding="utf-8", newline="") as file:
            held = file.read()
            seen = os.fstat(file.fileno())
        if "inode" in asked and (asked["device"], asked["inode"]) != (
            str(seen.st_dev),
            str(seen.st_ino),
        ):
            stdout.write(b"error not the file you read\n")
        elif held != text:
            stdout.write(b"error the file changed\n")
        else:
            with open(path, "w", encoding="utf-8", newline="") as file:
                file.write(comment(text, fields))
            if "--write-then-exit" in flags:
                sys.exit(5)
            stdout.write(b"ok 7\nwritten")
        stdout.flush()
        continue
    if operation not in ("body", "threads", "comment"):
        stdout.write(f"error unknown operation {operation}\n".encode())
        stdout.flush()
        continue
    if operation == "comment" and "--no-comment" in flags:
        stdout.write(b"error unknown operation comment\n")
        stdout.flush()
        continue
    if operation == "comment":
        try:
            result = comment(text, fields).encode()
        except ValueError as error:
            stdout.write(f"error {error}\n".encode())
            stdout.flush()
            continue
    else:
        result = (body(text) if operation == "body" else threads(text, names)).encode()
    if "--echo-env" in flags:
        result = os.environ.get(flags[flags.index("--echo-env") + 1], "").encode()
    if "--notice" in flags:
        stdout.write(f"ready {operation}\n".encode())
    stdout.write(f"ok {len(result)}\n".encode() + result)
    stdout.flush()
