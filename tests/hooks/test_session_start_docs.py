import io
import itertools
import json
import os
from pathlib import Path

import pytest

from lemonaid.docs import mode, paths
from lemonaid.hooks import session_start


def _start(monkeypatch, capsys, source: str, harness: str = "codex", session: str = "") -> str:
    given = {"source": source, **({"session_id": session} if session else {})}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(given)))
    session_start.handle(harness)
    out = capsys.readouterr().out
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""


@pytest.fixture
def context_doc(tmp_path):
    (tmp_path / "rules.md").write_text("RULES")
    (tmp_path / "root.md").write_text("ROOT\n@rules.md\n")
    Path(os.environ["LEMONAID_CONFIG"]).write_text(
        f'[codex]\ncontext_doc = "{tmp_path / "root.md"}"\n'
    )


@pytest.mark.usefixtures("context_doc")
@pytest.mark.parametrize("source", ["startup", "clear", "compact"])
def test_a_fresh_history_gets_the_doc_and_its_imports(monkeypatch, capsys, source):
    text = _start(monkeypatch, capsys, source)

    assert "ROOT" in text and "RULES" in text


def test_docs_classic_names_the_root_in_place_of_codex_context_doc(monkeypatch, capsys, tmp_path):
    (tmp_path / "root.md").write_text("ROOT")
    (tmp_path / "old.md").write_text("OLD")
    Path(os.environ["LEMONAID_CONFIG"]).write_text(
        f'[docs]\nclassic = "{tmp_path / "root.md"}"\n'
        f'[codex]\ncontext_doc = "{tmp_path / "old.md"}"\n'
    )

    text = _start(monkeypatch, capsys, "startup")

    assert "ROOT" in text and "OLD" not in text


@pytest.mark.usefixtures("context_doc")
def test_a_lemon_given_packages_gets_classic_until_packages_are_built(monkeypatch, capsys):
    monkeypatch.setenv("LEMONAID_DOCS", "packages")

    assert "RULES" in _start(monkeypatch, capsys, "startup")


@pytest.mark.usefixtures("context_doc")
@pytest.mark.parametrize("source", ["resume", "fork"])
def test_a_history_that_already_holds_it_gets_nothing(monkeypatch, capsys, source):
    assert _start(monkeypatch, capsys, source) == ""


@pytest.mark.usefixtures("context_doc")
def test_a_new_thread_whose_first_event_is_a_resume_gets_the_doc_once(monkeypatch, capsys):
    first = _start(monkeypatch, capsys, "resume", session="t1")

    assert first.count("ROOT") == 1 and first.count("RULES") == 1
    assert _start(monkeypatch, capsys, "resume", session="t1") == ""


@pytest.mark.usefixtures("context_doc")
@pytest.mark.parametrize("source", ["startup", "clear", "compact"])
def test_only_a_fresh_history_gets_the_doc_again(monkeypatch, capsys, source):
    assert "RULES" in _start(monkeypatch, capsys, source, session="t1")
    assert _start(monkeypatch, capsys, "resume", session="t1") == ""
    assert "RULES" in _start(monkeypatch, capsys, source, session="t1")


@pytest.mark.usefixtures("context_doc")
def test_a_resume_whose_record_cannot_be_kept_gets_nothing(monkeypatch, capsys):
    blocked = paths.sessions()
    blocked.parent.mkdir(parents=True, exist_ok=True)
    blocked.write_text("a file where the folder goes")

    assert _start(monkeypatch, capsys, "resume", session="t1") == ""
    assert "RULES" in _start(monkeypatch, capsys, "startup", session="t1")


@pytest.mark.usefixtures("context_doc")
def test_a_resume_whose_record_cannot_be_read_gets_nothing(monkeypatch, capsys):
    _start(monkeypatch, capsys, "startup", session="t1")
    mode._began_path("codex", "t1").chmod(0o200)

    assert _start(monkeypatch, capsys, "resume", session="t1") == ""


@pytest.mark.usefixtures("context_doc")
@pytest.mark.parametrize("failing", [1, 2, 3])
def test_a_new_thread_gets_the_doc_once_when_one_write_of_its_record_fails(
    monkeypatch, capsys, failing
):
    write, writes = Path.write_text, itertools.count(1)

    def flaky(path: Path, *args, **kwargs) -> int:
        if path.parent == paths.sessions() and next(writes) == failing:
            raise OSError("no space left")

        return write(path, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", flaky)

    texts = [_start(monkeypatch, capsys, "resume", session="t1") for _ in range(3)]

    assert sum("RULES" in text for text in texts) == 1


@pytest.mark.usefixtures("context_doc")
def test_claude_loads_its_own_docs(monkeypatch, capsys):
    assert _start(monkeypatch, capsys, "startup", harness="claude") == ""


def test_no_context_doc_configured_injects_nothing(monkeypatch, capsys):
    assert _start(monkeypatch, capsys, "startup") == ""


def test_a_missing_context_doc_does_not_break_the_start(monkeypatch, capsys, tmp_path):
    Path(os.environ["LEMONAID_CONFIG"]).write_text(
        f'[codex]\ncontext_doc = "{tmp_path / "gone.md"}"\n'
    )

    assert _start(monkeypatch, capsys, "startup") == ""


def test_a_broken_config_keeps_stdout_one_json_value(monkeypatch, capsys):
    Path(os.environ["LEMONAID_CONFIG"]).write_text("[broken\n")
    monkeypatch.setattr(session_start, "context", lambda data, harness: "BRIEF")
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"source": "startup"})))

    session_start.handle("codex")

    out = json.loads(capsys.readouterr().out)
    assert out["hookSpecificOutput"]["additionalContext"] == "BRIEF"


def test_a_thread_resumed_into_classic_gets_the_doc_once_even_without_roots(
    monkeypatch, capsys, tmp_path
):
    (tmp_path / "root.md").write_text("ROOT")
    config = Path(os.environ["LEMONAID_CONFIG"])
    config.write_text(f'[docs]\nclassic = "{tmp_path / "root.md"}"\nroots = ["{tmp_path}"]\n')
    monkeypatch.setenv("LEMONAID_DOCS", "packages")
    assert _start(monkeypatch, capsys, "startup", session="t1") == ""

    mode.record("codex", "t1", "classic")
    config.write_text(f'[docs]\nclassic = "{tmp_path / "root.md"}"\n')

    assert "ROOT" in _start(monkeypatch, capsys, "resume", session="t1")
    assert _start(monkeypatch, capsys, "resume", session="t1") == ""


@pytest.mark.parametrize(("ran_in", "gets_it"), [("packages", True), ("classic", False)])
def test_a_thread_started_before_starts_were_noted_gets_the_doc_only_after_a_change(
    monkeypatch, capsys, tmp_path, ran_in, gets_it
):
    (tmp_path / "root.md").write_text("ROOT")
    Path(os.environ["LEMONAID_CONFIG"]).write_text(
        f'[docs]\nclassic = "{tmp_path / "root.md"}"\nroots = ["{tmp_path}"]\n'
    )
    older = paths.session_mode("codex", "t2")
    older.parent.mkdir(parents=True)
    older.write_text(ran_in)  # what an older build left: no note of its start

    mode.record("codex", "t2", "classic")

    assert ("ROOT" in _start(monkeypatch, capsys, "resume", session="t2")) == gets_it
