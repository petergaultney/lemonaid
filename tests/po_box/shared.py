import argparse
import subprocess
from pathlib import Path

import pytest

import lemonaid.brief.cli
import lemonaid.messages.cli
import lemonaid.po_box.cli
from lemonaid.brief import attached, identity
from lemonaid.brief import store as brief_store
from lemonaid.inbox import db


def configure_po_box(monkeypatch, tmp_path: Path, owner: str = "sam") -> Path:
    root = tmp_path / "lemon-post"
    root.mkdir()
    config = tmp_path / "config.toml"
    config.write_text(f'[po-box]\nroot = "{root}"\nowner = "{owner}"\n')
    monkeypatch.setenv("LEMONAID_CONFIG", str(config))
    return root


@pytest.fixture(autouse=True)
def no_inherited_session_identity(monkeypatch):
    for name in ("LEMONAID_CHANNEL", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "TMUX_PANE"):
        monkeypatch.delenv(name, raising=False)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers()
    lemonaid.messages.cli.add_tell_parser(subparsers)
    lemonaid.messages.cli.setup_parser(subparsers)
    lemonaid.po_box.cli.setup_parser(subparsers)
    lemonaid.brief.cli.setup_parser(subparsers)
    return parser


def run(*arguments: str) -> None:
    args = _parser().parse_args(arguments)
    args.func(args)


def attach(channel: str, name: str, header: str = "") -> tuple[str, Path]:
    path = brief_store.briefs_dir() / f"{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{header}# {name} work\n")
    with db.connect() as conn:
        db.add(conn, channel, "", metadata={})
        attached.attach(conn, channel, path)
        return identity.ensure(conn, path), path


def keypair(folder: Path, name: str, kind: str = "ed25519") -> Path:
    """A throwaway key with no passphrase; returns the private key's path, `.pub` beside it."""
    folder.mkdir(parents=True, exist_ok=True)
    key = folder / name
    subprocess.run(
        ["ssh-keygen", "-q", "-t", kind, "-N", "", "-C", name, "-f", str(key)], check=True
    )
    return key


def public(key: Path) -> str:
    return key.with_suffix(".pub").read_text()
