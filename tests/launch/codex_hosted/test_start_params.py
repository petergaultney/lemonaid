from pathlib import Path

import pytest

from lemonaid.launch import codex_hosted


def test_a_line_s_flags_become_the_daemon_s_thread_settings():
    words = [
        "codex",
        "--remote",
        "unix://",
        "-m",
        "gpt-6.2-sol",
        "-c",
        'model_reasoning_effort="low"',
        "-c",
        'projects={"/w"={trust_level="trusted"}}',
        '--config=sandbox_workspace_write.writable_roots=["/a"]',
        "--enable",
        "goals",
        "-s",
        "workspace-write",
        "--no-alt-screen",
    ]
    assert codex_hosted.start_params(words, Path("/w")) == {
        "cwd": "/w",
        "model": "gpt-6.2-sol",
        "sandbox": "workspace-write",
        "config": {
            "model_reasoning_effort": "low",
            "projects": {"/w": {"trust_level": "trusted"}},
            "sandbox_workspace_write.writable_roots": ["/a"],
            "features.goals": True,
        },
    }


def test_a_value_that_isn_t_toml_is_passed_as_the_string_codex_would_read():
    assert codex_hosted.start_params(["codex", "-c", "model=gpt-x"], Path("/w"))["config"] == {
        "model": "gpt-x"
    }


def test_a_flag_the_daemon_can_t_take_is_refused_rather_than_dropped():
    with pytest.raises(ValueError, match="--no-daemon"):
        codex_hosted.start_params(["codex", "--remote", "unix://", "--no-daemon"], Path("/w"))
