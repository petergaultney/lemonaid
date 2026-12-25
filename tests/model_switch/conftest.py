import pytest

from lemonaid.harness import model_picker


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(model_picker, "POLL_SECONDS", 0.001)
