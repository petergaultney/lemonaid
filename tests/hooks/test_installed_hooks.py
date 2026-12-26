"""What installing writes. Codex trusts each hook by a hash of it, so any change here stops a
user's hooks until they trust them again."""

import json
from pathlib import Path

import pytest

from lemonaid.hooks import install

_INSTALLED = json.loads(Path(__file__).with_name("installed_hooks.json").read_text())


@pytest.mark.parametrize("harness", install.HARNESSES)
def test_a_fresh_install_writes_the_same_hooks_as_before(tmp_path, harness):
    path = tmp_path / "settings.json"

    install.install(harness, path)

    assert json.loads(path.read_text()) == _INSTALLED[harness]
