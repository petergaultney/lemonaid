"""A vault and a lemon whose brief links into it, for the vault note tests."""

import pytest

from lemonaid.brief import attached
from lemonaid.brief import store as brief_store
from lemonaid.inbox import db

from .shared import CHANNEL


@pytest.fixture
def vault(tmp_path):
    root = tmp_path / "trove"
    (root / "Plans").mkdir(parents=True)
    (root / "Plans" / "launch.md").write_text("# Launch\n\n## Risks\n\nnone\n")
    (root / "Plans" / "other.md").write_text("other\n")
    return root


@pytest.fixture
def brief():
    path = brief_store.briefs_dir() / "worker.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# Worker\n")
    with db.connect() as conn:
        db.register_working(conn, CHANNEL, "", name="worker", switch_source="tmux")
        attached.attach(conn, CHANNEL, path)
    return path
