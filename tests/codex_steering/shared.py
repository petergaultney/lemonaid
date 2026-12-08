"""A daemon on a unix socket whose answer to each method a test chooses."""

import contextlib
import json
import tempfile
import threading
import typing as ty
from collections import abc
from pathlib import Path

from websockets.sync import server

THREAD = "thread-1"
TURN = "turn-2"

Answer = ty.Callable[[dict[str, ty.Any]], dict[str, ty.Any] | None]  # None hangs up


def result(value: dict[str, ty.Any]) -> Answer:
    return lambda request: {"result": value}


def error(message: str) -> Answer:
    return lambda request: {"error": {"code": -32600, "message": message}}


def hang_up(request: dict[str, ty.Any]) -> None:
    return None


def turn(id: str, status: str, clients: abc.Sequence[str | None] = (None,)) -> dict[str, ty.Any]:
    return {
        "id": id,
        "status": status,
        "items": [
            {"type": "agentMessage", "id": f"{id}-a"},
            *(
                {"type": "userMessage", "id": f"{id}-{i}", "clientId": client, "content": []}
                for i, client in enumerate(clients)
            ),
        ],
    }


def turns(*newest_first: dict[str, ty.Any]) -> Answer:
    """`thread/turns/list`: the newest only for `limit: 1`, all of them otherwise."""

    def answer(request: dict[str, ty.Any]) -> dict[str, ty.Any]:
        limit = request["params"]["limit"]
        return {"result": {"data": list(newest_first[:limit]), "nextCursor": None}}

    return answer


@contextlib.contextmanager
def daemon(answers: dict[str, Answer]) -> abc.Iterator[tuple[str, list[dict[str, ty.Any]]]]:
    """The daemon's address, and each request it got. Its socket is under /tmp, since a
    unix socket's path is limited to about 100 bytes."""
    seen: list[dict[str, ty.Any]] = []
    answers = {"initialize": result({}), **answers}

    def handle(connection):
        for raw in connection:
            request = json.loads(raw)
            seen.append(request)
            if "id" not in request:
                continue

            reply = answers[request["method"]](request)
            if reply is None:
                connection.close()
                return

            connection.send(json.dumps({"id": request["id"], **reply}))

    with tempfile.TemporaryDirectory(dir="/tmp") as directory:
        socket = Path(directory) / "control.sock"
        with server.unix_serve(handle, str(socket)) as served:
            threading.Thread(target=served.serve_forever, daemon=True).start()
            yield f"unix://{socket}", seen
            served.shutdown()


def methods(seen: abc.Iterable[dict[str, ty.Any]]) -> list[str]:
    return [each["method"] for each in seen if "id" in each]
