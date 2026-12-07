"""Tests for tmux status-line window names."""

from pathlib import Path
from subprocess import CompletedProcess

from lemonaid import window_status


def test_documented_tmux_status_formats_read_the_labels_without_a_process():
    docs = (Path(__file__).resolve().parents[1] / "docs" / "tmux.md").read_text()
    lines = {
        option: next(line for line in docs.splitlines() if line.startswith(f"setw -g {option} "))
        for option in ("window-status-format", "window-status-current-format")
    }

    assert "#{@lemonaid_label}" in lines["window-status-format"]
    assert "#{@lemonaid_label_current}" in lines["window-status-current-format"]
    assert all("#(" not in line and "#{pane_current_command}" in line for line in lines.values())


def test_configured_exact_process_replaces_the_directory():
    formatted = window_status.format_window(
        "/work/filter-guard",
        "queue-console",
        named_processes=("queue-console",),
    )

    assert "queue-console" in formatted
    assert "filter-guard" not in formatted


def test_configured_python_entrypoint_replaces_the_directory(monkeypatch):
    monkeypatch.setattr(
        window_status.subprocess,
        "run",
        lambda *args, **kwargs: CompletedProcess(
            args[0], 0, "123 /venv/bin/python /venv/bin/queue-console serve\n", ""
        ),
    )

    formatted = window_status.format_window(
        "/work/filter-guard",
        "python3.14",
        "user@host: /work/filter-guard | xonsh",
        pane_pid="42",
        named_processes=("queue-console",),
    )

    assert "queue-console" in formatted
    assert "filter-guard" not in formatted


def test_configured_entrypoint_is_found_behind_a_launcher(monkeypatch):
    monkeypatch.setattr(
        window_status.subprocess,
        "run",
        lambda *args, **kwargs: CompletedProcess(args[0], 0, "123 mise queue-console\n", ""),
    )

    formatted = window_status.format_window(
        "/work/eula-mgt",
        "mise",
        "user@host: /work/eula-mgt | xonsh",
        pane_pid="42",
        named_processes=("queue-console",),
    )

    assert "queue-console" in formatted
    assert "eula-mgt" not in formatted


def test_unconfigured_python_entrypoint_still_uses_the_directory(monkeypatch):
    monkeypatch.setattr(
        window_status.subprocess,
        "run",
        lambda *args, **kwargs: CompletedProcess(
            args[0], 0, "123 /venv/bin/python /venv/bin/queue-console serve\n", ""
        ),
    )

    formatted = window_status.format_window(
        "/work/filter-guard",
        "python3.14",
        "user@host: /work/filter-guard | xonsh",
        pane_pid="42",
    )

    assert "filter-guard" in formatted
    assert "queue-console" not in formatted


def test_codex_behind_python_shell_ignores_task_title(monkeypatch):
    monkeypatch.setattr(
        window_status.subprocess,
        "run",
        lambda *args, **kwargs: CompletedProcess(
            args[0], 0, "95117 node /opt/node/bin/codex REVIEW #81 delivery service\n", ""
        ),
    )

    formatted = window_status.format_window(
        "/work/delivery-service",
        "python3.14",
        "Unable to read required context | delivery-service",
        pane_pid="95113",
    )

    assert "codex" in formatted
    assert "Unable to read required context" not in formatted
    assert "delivery-service" not in formatted


def test_configured_title_wins_even_when_it_matches_the_directory():
    formatted = window_status.format_window(
        "/work/queue-console",
        "python3.14",
        "queue-console",
        named_processes=("queue-console",),
    )

    assert formatted.count("queue-console") == 1
    assert ": " not in formatted


def test_node_task_title_does_not_become_process_name(monkeypatch):
    monkeypatch.setattr(
        window_status.subprocess,
        "run",
        lambda *args, **kwargs: CompletedProcess(args[0], 0, "", ""),
    )

    formatted = window_status.format_window(
        "/work/billing-eula",
        "node",
        "Install slack plugin | billing-eula",
        pane_pid="42",
    )

    assert "Install" not in formatted
    assert "node" in formatted
    assert "billing-eula" in formatted


def test_python_task_title_does_not_become_process_name():
    formatted = window_status.format_window(
        "/work/main",
        "python3.14",
        "Review backend sandbox PRs | main",
    )

    assert "Review" not in formatted
    assert formatted.startswith("$")
    assert "main" in formatted


def test_an_osc7_url_shows_its_directory_decoded():
    formatted = window_status.format_window("file://host.local/work/with%20space", "zsh")

    assert "with space" in formatted
    assert "%20" not in formatted


def test_an_escaped_percent_in_an_osc7_url_shows_as_a_percent():
    formatted = window_status.format_window("file://host.local/work/%2541", "zsh")  # dir `%41`

    assert "%41" in formatted


def test_a_plain_path_keeps_its_percent_escapes():
    formatted = window_status.format_window("/work/with%20space", "zsh")

    assert "with%20space" in formatted


def test_a_title_naming_an_encoded_osc7_directory_is_not_an_app():
    formatted = window_status.format_window(
        "file://host.local/work/caf%C3%A9", "python3.14", "café"
    )

    assert formatted.startswith("$")
    assert "café:" not in formatted


def test_claude_exe_reads_as_claude_in_claudes_color():
    green = window_status.PROCESS_COLORS["claude"]

    assert window_status.format_window("/work/repo", "claude.exe") == (
        f"#[fg={green}]claude#[fg=default]"
    )
    assert window_status.format_process("claude.exe", False) == f"#[fg={green}]claude#[fg=default]"
    assert window_status.format_process("2.1.12", False) == f"#[fg={green}]claude#[fg=default]"


def _lemon_label(harness: str) -> str:
    """A stand-in for a lemon's rendered label, showing the harness it was given."""
    return f"lemon on {harness}"


def test_a_lemons_label_is_the_whole_label_of_a_claude_or_codex_window():
    for process, harness in (
        ("claude", "claude"),
        ("claude.exe", "claude"),
        ("2.1.12", "claude"),
        ("codex", "codex"),
    ):
        for active in (False, True):
            assert (
                window_status.format_window(
                    "/work/repo", process, active=active, labeller=_lemon_label
                )
                == f"lemon on {harness}"
            )


def test_a_lemons_label_is_used_when_only_the_title_names_the_harness():
    assert window_status.format_window("/work/repo", "node", "codex", labeller=_lemon_label) == (
        "lemon on codex"
    )
    assert window_status.format_window(
        "/work/repo", "node", "serve", labeller=_lemon_label
    ) == window_status.format_window("/work/repo", "node", "serve")


def test_a_lemons_label_is_not_used_once_its_pane_runs_something_else():
    for process in ("zsh", "vim", "opencode", "sleep", None):
        assert window_status.format_window(
            "/work/repo", process, labeller=_lemon_label
        ) == window_status.format_window("/work/repo", process)


def test_no_lemon_label_leaves_a_claude_label_as_it_was():
    usual = window_status.format_window("/work/repo", "claude")

    assert window_status.format_window("/work/repo", "claude", labeller=None) == usual
    assert window_status.format_window("/work/repo", "claude", labeller=lambda _: None) == usual
    assert "codex" in window_status.format_window("/work/repo", "codex", labeller=lambda _: None)
