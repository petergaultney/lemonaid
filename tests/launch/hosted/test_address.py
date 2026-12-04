from lemonaid.launch import hosted


def test_only_a_unix_remote_is_hosted_by_lemonaid():
    assert hosted.address("codex --remote unix:// -m x") == "unix://"
    assert hosted.address("env -u P codex --remote=unix:///s.sock") == "unix:///s.sock"
    assert hosted.address("codex --remote ws://host:1") == ""
    assert hosted.address("codex --no-daemon") == ""
    assert hosted.address("claude --remote unix://") == ""
