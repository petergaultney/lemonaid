from lemonaid.launch import codex_hosted


def test_only_a_unix_remote_is_hosted_by_lemonaid():
    assert codex_hosted.address("codex --remote unix:// -m x") == "unix://"
    assert codex_hosted.address("env -u P codex --remote=unix:///s.sock") == "unix:///s.sock"
    assert codex_hosted.address("/usr/bin/env -u P codex --remote unix://") == "unix://"
    assert codex_hosted.address("nice -n 5 codex --remote unix://") == "unix://"
    assert codex_hosted.address("codex --remote ws://host:1") == ""
    assert codex_hosted.address("codex --no-daemon") == ""
    assert codex_hosted.address("claude --remote unix://") == ""
