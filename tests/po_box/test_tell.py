"""`tell owner/lemon` with PO boxes in several shared folders."""

import datetime
import shutil
from pathlib import Path

from lemonaid.config import load_config
from lemonaid.messages import store
from lemonaid.po_box import cards, enrollment

from . import shared
from .shared import no_inherited_session_identity  # noqa: F401


def _two_folders(monkeypatch, tmp_path: Path) -> tuple[Path, Path]:
    mine, team = tmp_path / "mine", tmp_path / "team"
    mine.mkdir()
    team.mkdir()
    config = tmp_path / "config.toml"
    config.write_text(
        f'[po-box]\nroot = "{mine}"\nowner = "ada"\n\n'
        f'[[po-box.folders]]\nroot = "{team}"\nowner = "sam.k"\n'
    )
    monkeypatch.setenv("LEMONAID_CONFIG", str(config))
    return mine, team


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


def test_mail_goes_through_the_folder_its_address_is_in_and_replies_come_back_there(
    capsys, monkeypatch, tmp_path
):
    mine, team = _two_folders(monkeypatch, tmp_path)
    recipient = _open_box("claude:recipient", "recipient")
    sender, _ = shared.attach("claude:sender", "sender")
    capsys.readouterr()

    shared.run("tell", "--channel", "claude:sender", f"sam.k/{recipient}", "Via the team folder")
    sent = capsys.readouterr().out.strip()

    held = (team / "lemons" / "sam.k" / recipient / "inbox" / f"{sent}.md").read_text()
    assert "From: sam.k: " in held and f"Reply-To: sam.k/{sender}" in held
    assert (mine / "lemons" / "ada" / sender).is_dir()  # every folder has the sender's box

    shared.run("mailbox", "next", "--self", "--channel", "claude:recipient")
    assert capsys.readouterr().out.endswith("Via the team folder\n")


def test_an_address_in_several_folders_goes_to_the_first(capsys, monkeypatch, tmp_path):
    mine, team = _two_folders(monkeypatch, tmp_path)
    recipient = _open_box("claude:recipient", "recipient")
    first = mine / "lemons" / "ada" / recipient
    second = team / "lemons" / "ada" / recipient
    shutil.copytree(first, second)
    capsys.readouterr()

    shared.run("tell", f"ada/{recipient}", "First folder wins")
    sent = capsys.readouterr().out.strip()
    assert (first / "inbox" / f"{sent}.md").is_file()

    shutil.rmtree(first)
    shared.run("tell", f"ada/{recipient}", "Found in the second folder")
    sent = capsys.readouterr().out.strip()
    assert (second / "inbox" / f"{sent}.md").is_file()


def test_mail_for_a_lemon_with_no_box_is_held_where_its_owner_has_a_live_box(
    capsys, monkeypatch, tmp_path
):
    mine, team = _two_folders(monkeypatch, tmp_path)
    (mine / "lemons" / "kim").mkdir(parents=True)  # left behind when kim's last box there closed
    cards.register(team, "kim", "other.AuditInk", "other", "", datetime.datetime.now(datetime.UTC))

    shared.run("tell", "kim/Ada", "Held for you")

    assert "held for it in " + str(team) in capsys.readouterr().err
    assert len(list((team / "requests" / "kim" / "Ada").glob("*.md"))) == 1
    assert not (mine / "requests").exists()


def test_a_folder_that_cant_renew_its_card_doesnt_stop_mail_from_the_others(
    capsys, monkeypatch, tmp_path
):
    mine, team = _two_folders(monkeypatch, tmp_path)
    nearly = datetime.datetime.now(datetime.UTC) - cards.LIFETIME + datetime.timedelta(hours=1)
    recipient, brief = shared.attach("claude:recipient", "recipient", "---\npo-box: true\n---\n")
    stuck = cards.register(mine, "ada", recipient, "recipient work", "", nearly)
    cards.register(team, "sam.k", recipient, "recipient work", "", nearly)
    shared.run("tell", f"ada/{recipient}", "Stuck in the read-only folder")
    shared.run("tell", f"sam.k/{recipient}", "Through the healthy folder")
    capsys.readouterr()
    stuck.folder.chmod(0o555)
    stuck.inbox.chmod(0o555)
    try:
        found = enrollment.sync(
            load_config().po_box,
            brief,
            store.mailbox_for_id(recipient),
            datetime.datetime.now(datetime.UTC),
        )
        assert [c.root for c in found] == [mine, team]

        shared.run("mailbox", "next", "--self", "--channel", "claude:recipient")
        assert capsys.readouterr().out.endswith("Through the healthy folder\n")
    finally:
        stuck.inbox.chmod(0o755)
        stuck.folder.chmod(0o755)


def test_po_box_list_names_each_boxs_folder(capsys, monkeypatch, tmp_path):
    mine, team = _two_folders(monkeypatch, tmp_path)
    recipient = _open_box("claude:recipient", "recipient")
    capsys.readouterr()

    shared.run("po-box", "list")

    assert capsys.readouterr().out.splitlines() == [
        f"ada/{recipient}\t\trecipient work\t{mine}",
        f"sam.k/{recipient}\t\trecipient work\t{team}",
    ]
