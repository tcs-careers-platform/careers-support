import pytest
import secrets


@pytest.fixture(autouse=True)
def test_identity(monkeypatch):
    monkeypatch.setenv("SERVICE_KEY", secrets.token_hex(32))
