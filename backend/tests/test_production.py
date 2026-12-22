import pytest
from app.db import Settings
from cryptography.fernet import Fernet
from pydantic import ValidationError


def config():
    return {
        "environment": "production",
        "port": 8916,
        "database_url": "postgresql://db/app",
        "test_database_url": "",
        "jwt_secret": "x" * 40,
        "genie_approval_key": Fernet.generate_key().decode(),
        "cors_origins": ["https://example.test"],
        "mcp_allowed_origins": ["https://example.test"],
        "mcp_allowed_hosts": ["127.0.0.1:8916", "api.example.test"],
    }


def test_production_uses_platform_port(monkeypatch):
    monkeypatch.delenv("GENIE_MCP_URL", raising=False)
    assert (
        Settings(_env_file=None, **config()).genie_mcp_url
        == "http://127.0.0.1:8916/mcp"
    )


@pytest.mark.parametrize(
    "invalid",
    [
        {"jwt_secret": ""},
        {"genie_approval_key": "bad"},
        {"database_url": ""},
        {"mcp_allowed_origins": ["http://example.test"]},
        {"cors_origins": ["https://*.example.test"]},
        {"mcp_allowed_hosts": ["*"]},
        {"genie_mcp_url": "http://127.0.0.1:8000/mcp"},
    ],
)
def test_production_fails_closed_without_printing_secrets(invalid, monkeypatch):
    monkeypatch.delenv("GENIE_MCP_URL", raising=False)
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, **(config() | invalid))
    assert "x" * 40 not in str(error.value)


def test_seeded_readiness(client):
    assert client.get("/ready").json() == {"status": "ready"}
