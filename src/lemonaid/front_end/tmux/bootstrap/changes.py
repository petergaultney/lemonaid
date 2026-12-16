"""Each change bootstrap makes to the user's setup, recorded as it is made, and its reversal."""

import dataclasses
from collections import abc

from ....config import load_config
from ....harness.claude import install_hooks
from ....hooks import install as hooks_install
from ....skills import compose, install, sources
from ... import tmux
from . import keys, record


def has_lemonaid_hooks(settings: dict) -> bool:
    return any(
        "lemonaid" in hook.get("command", "")
        for entries in settings.get("hooks", {}).values()
        for entry in entries
        for hook in entry.get("hooks", [])
    )


def add_hooks() -> None:
    if not has_lemonaid_hooks(install_hooks.load(install_hooks.settings_path())):
        record.save(dataclasses.replace(record.load(), hooks=True))
    hooks_install.install("claude")


def add_skills() -> None:
    owners = sources.catalog(sources.locate(load_config().skill_sources))
    target = install.harness_skill_dirs()["claude"]
    for name in sources.default_names(owners):
        text = compose.render(owners[name].dir, compose.default_user_dir(), name, "claude").text
        rendered = install.write_rendered(install.default_rendered_dir("claude"), name, text)
        install.link("claude", target / name, rendered, text, install.rendered_root())


def bind_key() -> str:
    """How to press the inbox key, or "" when the user has their own use for it."""
    bound = keys.bind()
    if bound.before is not None:
        made = record.load()
        record.save(dataclasses.replace(made, keys={**made.keys, record.server(): bound.before}))
    return bound.press


def show_inbox(session: str, can_follow: bool) -> bool:
    """Open the inbox beside *session*'s lemon; run by tmux, which says which window that is."""
    if can_follow and not tmux.scratch.follow_chosen():
        tmux.scratch.bootstrap_follow(True)
        made = record.load()
        record.save(
            dataclasses.replace(made, follow=[*made.follow, record.socket_of(record.server())])
        )
    opened = tmux.run(["run-shell", "-t", f"={session}:", "lemonaid tmux scratch --ensure"])
    return opened.returncode == 0


def reverse() -> abc.Iterator[str]:
    """Put back what was recorded, and only that; the lines to print."""
    made = record.load()
    for server, before in made.keys.items():
        if record.same_server(server):
            keys.restore(before, record.socket_of(server))
    for socket in made.follow:
        tmux.scratch.forget_follow(socket)
    if made.hooks:
        yield from hooks_install.uninstall("claude")
    elif has_lemonaid_hooks(install_hooks.load(install_hooks.settings_path())):
        yield (
            "Kept lemonaid's Claude hooks, because bootstrap wasn't what first installed them."
            " `lemonaid hooks install --harness claude --uninstall` removes them."
        )
    record.save(record.Record(lemons=made.lemons, servers=made.servers))
