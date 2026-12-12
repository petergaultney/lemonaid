import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import pytest

from lemonaid.po_box import sshsig

from .shared import keypair


def test_only_type_and_key_reach_allowed_signers():
    text = "\n".join(
        [
            "ssh-ed25519 AAAAC3Nza ada@laptop",
            'cert-authority,namespaces="git" ssh-ed25519 AAAAC3Nzb',
            "not a key",
            "sk-ssh-ed25519@openssh.com AAAAGnNr",
        ]
    )

    assert sshsig.public_keys(text) == [
        "ssh-ed25519 AAAAC3Nza",
        "sk-ssh-ed25519@openssh.com AAAAGnNr",
    ]


def test_a_hardware_key_is_refused_for_signing(tmp_path):
    key = tmp_path / "yubi.pub"
    key.write_text("sk-ssh-ed25519@openssh.com AAAAGnNrLXNzaC1lZDI1NTE5 ada\n")

    with pytest.raises(sshsig.SigningError, match="needs a touch"):
        sshsig.sign(b"data", key)


def test_a_signature_in_another_namespace_does_not_verify(tmp_path):
    key = keypair(tmp_path, "ada")
    made = subprocess.run(
        ["ssh-keygen", "-Y", "sign", "-n", "git", "-f", str(key)],
        input=b"data",
        capture_output=True,
        check=True,
    )
    signature = "".join(made.stdout.decode().splitlines()[1:-1])
    public = key.with_suffix(".pub").read_text()

    assert not sshsig.verify(b"data", signature, "ada", sshsig.public_keys(public))
    assert sshsig.verify(b"data", sshsig.sign(b"data", key), "ada", sshsig.public_keys(public))


@pytest.mark.skipif(not shutil.which("ssh-agent"), reason="needs ssh-agent")
def test_a_public_key_signs_through_the_agent_holding_its_private_half(tmp_path, monkeypatch):
    key = keypair(tmp_path, "ada")
    short = Path(tempfile.mkdtemp(prefix="la-", dir="/tmp"))  # a socket path must be short
    socket = short / "agent.sock"
    agent = subprocess.Popen(["ssh-agent", "-D", "-a", str(socket)], stdout=subprocess.DEVNULL)
    try:
        monkeypatch.setenv("SSH_AUTH_SOCK", str(socket))
        for _ in range(50):
            if socket.exists():
                break
            time.sleep(0.1)
        subprocess.run(["ssh-add", "-q", str(key)], check=True, env=os.environ)
        public = key.with_suffix(".pub")
        key.unlink()

        signature = sshsig.sign(b"data", public)

        assert sshsig.verify(b"data", signature, "ada", sshsig.public_keys(public.read_text()))
    finally:
        agent.terminate()
        agent.wait()
        shutil.rmtree(short, ignore_errors=True)
