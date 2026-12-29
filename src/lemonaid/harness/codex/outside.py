"""Whether a Codex thread runs outside the sandbox this process runs in (`dev_sandbox`).

The shared daemon serves lemons on both sides, and a terminal attached to it can change
threads with no record of it. So only a `--no-daemon` terminal, which runs its own threads,
can be in the sandbox.
"""

from collections import abc

from ... import dev_sandbox
from .. import launch_args
from . import invocation, processes


def _own_terminals(thread: str) -> abc.Iterator[int]:
    """The processes that run *thread*, or none when the shared daemon may be one of them."""
    found = [each for each in processes.running() or [] if each.thread == thread]
    if all(each.tty and invocation.own_server(launch_args.argv(each.pid)) for each in found):
        yield from (each.pid for each in found)


def refusal(thread: str) -> str:
    why = dev_sandbox.refusal(_own_terminals(thread))
    return f"{why}, or without `--no-daemon`" if why else ""
