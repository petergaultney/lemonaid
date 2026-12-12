"""`tell owner/lemon` with signing set up, read back with `mailbox next`."""

import datetime
from pathlib import Path

import pytest

from lemonaid.config import load_config
from lemonaid.messages import store
from lemonaid.po_box import enrollment, github_keys

from . import shared
from .shared import no_inherited_session_identity  # noqa: F401


def _configure(monkeypatch, tmp_path: Path, key: Path) -> Path:
    root = tmp_path / "lemon-post"
    root.mkdir()
    config = tmp_path / "config.toml"
    config.write_text(
        f'[po-box]\nroot = "{root}"\nowner = "ada"\ngithub = "ada-gh"\nsigning_key = "{key}"\n'
    )
    monkeypatch.setenv("LEMONAID_CONFIG", str(config))
    monkeypatch.setenv("LEMONAID_STATE_DIR", str(tmp_path / "state"))
    return root


def _open_box(channel: str, name: str) -> str:
    lemon_id, brief = shared.attach(channel, name)
    shared.run("brief", "po-box", "--channel", channel)
    enrollment.sync(
        load_config().po_box,
        brief,
        store.mailbox_for_id(lemon_id),
        datetime.datetime.now(datetime.UTC),
    )
    return lemon_id


def test_signed_mail_between_ones_own_lemons_arrives_verified(capsys, monkeypatch, tmp_path):
    key = shared.keypair(tmp_path / "keys", "ada")
    _configure(monkeypatch, tmp_path, key)
    monkeypatch.setattr(github_keys, "from_github", lambda login: shared.public(key))
    recipient = _open_box("claude:recipient", "recipient")
    shared.attach("claude:sender", "sender")
    capsys.readouterr()

    shared.run("tell", "--channel", "claude:sender", f"ada/{recipient}", "Signed hello")
    shared.run("mailbox", "next", "--self", "--channel", "claude:recipient")

    out = capsys.readouterr().out
    assert "PO box mail signed by GitHub user ada-gh (verified)" in out
    assert out.endswith("Signed hello\n")


def test_tell_refuses_to_send_unsigned_when_signing_fails(capsys, monkeypatch, tmp_path):
    root = _configure(monkeypatch, tmp_path, tmp_path / "missing.pub")
    recipient = _open_box("claude:recipient", "recipient")
    capsys.readouterr()

    with pytest.raises(SystemExit, match="1"):
        shared.run("tell", f"ada/{recipient}", "Unsigned?")

    assert "Not sent: can't read signing key" in capsys.readouterr().err
    assert not list((root / "lemons" / "ada" / recipient / "inbox").glob("*.md"))
