import os
import sys
import textwrap

from lemonaid_slack import handoff, session

from .shared import SESSION


def _window(tmp_path, sends: str):
    """A fake Lemonaid.app that says something, as the real one does, then writes *sends* to the
    pipe `--hand-off` names."""
    path = tmp_path / "window"
    path.write_text(
        f"#!{sys.executable}\n"
        + textwrap.dedent(
            f"""
            import os, sys
            open({str(tmp_path / "opened")!r}, "w").write(sys.argv[1])
            print("Waiting for the page to hold a Slack web token", flush=True)
            os.write(int(sys.argv[3]), {sends!r}.encode())
            """
        )
    )
    path.chmod(0o755)
    return path


def test_sign_in_returns_only_what_the_window_hands_off(tmp_path, capfd):
    window = _window(tmp_path, session.encode(SESSION))

    found = handoff.sign_in(window, "https://acme.slack.com/")

    assert session._parse(found) == SESSION
    assert (tmp_path / "opened").read_text() == "https://acme.slack.com/"
    out, err = capfd.readouterr()
    assert (out, err) == ("", "Waiting for the page to hold a Slack web token\n")


def test_a_window_closed_before_signing_in_hands_off_nothing(tmp_path):
    assert handoff.sign_in(_window(tmp_path, ""), "https://acme.slack.com/") == ""


def test_keep_writes_the_session_import_reads():
    read, write = os.pipe()

    handoff.keep(write)(SESSION)

    with os.fdopen(read) as pipe:
        assert session._parse(pipe.read()) == SESSION
