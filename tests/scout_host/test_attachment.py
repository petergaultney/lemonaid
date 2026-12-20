from lemonaid.brief import attached
from lemonaid.inbox import db
from lemonaid.watch import attachment


def test_a_polling_scout_sees_another_connections_commit_and_a_replaced_database(tmp_path):
    path = tmp_path / "brief.md"
    channel = "codex:test"
    replacement = tmp_path / "replacement.db"
    with db.connect() as writer, db.connect(replacement) as other:
        attached.attach(writer, channel, path)
        attached.attach(other, channel, path)
    with attachment.checker(path, channel, lambda: True, polling=True) as check:
        assert check()
        with db.connect() as writer:
            attached.detach(writer, channel)
        assert not check()
        replacement.replace(db.get_db_path())
        assert check()
