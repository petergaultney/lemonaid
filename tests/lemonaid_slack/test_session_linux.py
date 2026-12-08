import dataclasses
import os
import stat
import types

import pytest
from keyring import errors as keyring_errors

from lemonaid_slack import host, session, session_linux, wakes

from .shared import COOKIE, SESSION, TOKEN


class _Keyring:
    def __init__(self) -> None:
        self.items: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, account: str) -> str | None:
        return self.items.get((service, account))

    def set_password(self, service: str, account: str, value: str) -> None:
        self.items[service, account] = value

    def delete_password(self, service: str, account: str) -> None:
        if self.items.pop((service, account), None) is None:
            raise keyring_errors.PasswordDeleteError("not found")


class _NoKeyring:
    def get_password(self, *_args):
        raise keyring_errors.NoKeyringError("no backend")

    set_password = delete_password = get_password


@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("LEMONAID_PLUGIN_STATE", str(tmp_path))
    monkeypatch.setattr(session, "_MAC", False)
    return tmp_path


def _use(monkeypatch, fake) -> None:
    monkeypatch.setattr(session_linux, "keyring", types.SimpleNamespace(**vars_of(fake)))


def vars_of(fake) -> dict:
    return {
        name: getattr(fake, name) for name in ("get_password", "set_password", "delete_password")
    }


def test_with_no_desktop_keyring_the_session_is_a_file_only_its_user_can_read(state, monkeypatch):
    _use(monkeypatch, _NoKeyring())
    assert session.load() is None

    session.save(SESSION)

    path = state / "session.json"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert session.load() == SESSION


def test_with_a_keyring_the_session_goes_there_and_no_file_is_left(state, monkeypatch):
    keyring = _Keyring()
    _use(monkeypatch, keyring)
    (state / "session.json").write_text("stale")
    os.chmod(state / "session.json", 0o600)

    session.save(SESSION)

    assert not (state / "session.json").exists()
    assert session.load() == SESSION
    assert TOKEN in next(iter(keyring.items.values()))


def test_a_session_copied_into_the_file_is_read_when_the_keyring_is_empty(state, monkeypatch):
    _use(monkeypatch, _Keyring())
    session.save(SESSION)
    keyring_value = session_linux.read()
    session.delete()
    (state / "session.json").write_text(keyring_value)
    os.chmod(state / "session.json", 0o600)

    assert session.load() == SESSION


def test_a_file_others_can_read_is_refused_with_its_fix(state, monkeypatch):
    _use(monkeypatch, _NoKeyring())
    session.save(SESSION)
    os.chmod(state / "session.json", 0o644)

    with pytest.raises(session.KeychainError, match="chmod 600") as caught:
        session.load()

    assert TOKEN not in str(caught.value) and COOKIE not in str(caught.value)


def test_delete_removes_both_and_says_whether_there_was_a_session(state, monkeypatch):
    _use(monkeypatch, _Keyring())
    assert not session.delete()

    session.save(SESSION)
    (state / "session.json").write_text("x")

    assert session.delete()
    assert session.load() is None
    assert not (state / "session.json").exists()


def test_an_exported_session_imports_on_another_host(state, monkeypatch):
    _use(monkeypatch, _NoKeyring())
    session.save(SESSION)
    exported = session.export()
    session.delete()

    assert session.import_(exported + "\n") == SESSION
    assert session.load() == SESSION


def test_importing_something_that_is_not_a_session_is_refused(state, monkeypatch):
    _use(monkeypatch, _NoKeyring())

    with pytest.raises(session.KeychainError):
        session.import_("not json")

    assert host.state_dir() == state
    assert session.load() is None


class _Outage(_Keyring):
    """A populated keyring that fails every call while `down`."""

    down = False

    def get_password(self, service, account):
        if self.down:
            raise keyring_errors.KeyringLocked("locked")

        return super().get_password(service, account)

    def set_password(self, service, account, value):
        if self.down:
            raise keyring_errors.KeyringLocked("locked")

        super().set_password(service, account, value)

    def delete_password(self, service, account):
        if self.down:
            raise keyring_errors.KeyringLocked("locked")

        super().delete_password(service, account)


def test_a_replacement_saved_during_a_keyring_outage_survives_its_recovery(state, monkeypatch):
    keyring = _Outage()
    _use(monkeypatch, keyring)
    session.save(SESSION)
    keyring.down = True
    newer = dataclasses.replace(SESSION, token="xoxc-new", captured_at=2000.0)

    session.save(newer)
    keyring.down = False

    assert session.load() == newer


def test_a_signout_the_keyring_refuses_is_reported_not_swallowed(state, monkeypatch):
    keyring = _Outage()
    _use(monkeypatch, keyring)
    session.save(SESSION)
    keyring.down = True

    with pytest.raises(session.KeychainError, match="keyring"):
        session.delete()

    keyring.down = False
    assert session.load() is None  # the user was told, and the session is not in effect


def test_a_keyring_that_fails_to_read_is_an_error_not_an_empty_store(state, monkeypatch):
    keyring = _Outage()
    _use(monkeypatch, keyring)
    keyring.down = True

    with pytest.raises(session.KeychainError):
        session.load()


def test_without_the_keyring_library_the_file_still_works(state, monkeypatch):
    monkeypatch.setattr(session_linux, "keyring", None)

    session.save(SESSION)

    assert session.load() == SESSION
    assert session.delete()


def test_a_signout_without_the_keyring_library_holds_when_the_library_returns(state, monkeypatch):
    keyring = _Keyring()
    _use(monkeypatch, keyring)
    session.save(SESSION)
    monkeypatch.setattr(session_linux, "keyring", None)

    session.delete()

    _use(monkeypatch, keyring)
    assert session.load() is None


def test_a_scratch_file_with_loose_permissions_cannot_leak_into_the_session(state, monkeypatch):
    _use(monkeypatch, _NoKeyring())
    (state / f"session.json.{os.getpid()}.tmp").write_text("old")
    os.chmod(state / f"session.json.{os.getpid()}.tmp", 0o666)

    session.save(SESSION)

    assert stat.S_IMODE((state / "session.json").stat().st_mode) == 0o600


def test_a_signout_from_a_process_that_sees_no_backend_holds_when_the_keyring_returns(
    state, monkeypatch
):
    keyring = _Outage()
    _use(monkeypatch, keyring)
    session.save(SESSION)
    _use(monkeypatch, _NoKeyring())  # a fresh process during a Secret Service outage

    session.delete()

    _use(monkeypatch, keyring)
    assert session.load() is None


def test_a_signout_that_fails_after_a_file_replacement_does_not_revive_the_older_session(
    state, monkeypatch
):
    keyring = _Outage()
    _use(monkeypatch, keyring)
    session.save(SESSION)
    keyring.down = True
    session.save(dataclasses.replace(SESSION, token="xoxc-new", captured_at=2000.0))

    with pytest.raises(session.KeychainError):
        session.delete()

    keyring.down = False
    assert session.load() is None


def test_a_session_saved_after_a_signout_is_live(state, monkeypatch):
    _use(monkeypatch, _NoKeyring())
    session.save(SESSION)
    session.delete()

    session.save(SESSION)

    assert session.load() == SESSION


def test_a_failed_signout_still_tells_an_open_socket_the_session_changed(state, monkeypatch):
    keyring = _Outage()
    _use(monkeypatch, keyring)
    session.save(SESSION)
    before = wakes.session_generation()
    keyring.down = True

    with pytest.raises(session.KeychainError):
        session.delete()

    assert wakes.session_generation() != before
