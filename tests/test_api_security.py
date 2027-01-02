import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.exc import SQLAlchemyError
from unittest.mock import MagicMock

from app import main


def test_hosted_requires_token(monkeypatch):
    monkeypatch.setattr(main, "environment", "supabase")
    monkeypatch.setattr(main.settings, "api_token", None)
    with pytest.raises(RuntimeError, match="API_TOKEN"):
        main.create_app()


def test_authenticated_routes(monkeypatch, capsys):
    token = "test" * 10
    monkeypatch.setattr(main.settings, "api_token", SecretStr(token))
    engine = MagicMock()
    monkeypatch.setattr(main, "engine", engine)
    with TestClient(main.create_app()) as client:
        assert client.get("/healthz").status_code == 200
        for method, path in [
            ("GET", "/stocks"), ("POST", "/stocks"), ("DELETE", "/stocks/PRIVATE"),
            ("GET", "/reports/weekly"), ("GET", "/readyz"), ("GET", "/docs"),
        ]:
            assert client.request(method, path).status_code == 401
        assert client.get("/readyz", headers={"Authorization": "Bearer wrong"}).status_code == 401
        engine.connect.assert_not_called()
        client.headers["Authorization"] = f"Bearer {token}"
        assert client.get("/readyz").status_code == 200
        engine.connect.side_effect = SQLAlchemyError("PRIVATE")
        assert client.get("/readyz").status_code == 503
        assert client.get("/docs").status_code == 404
        assert client.get("/stocks/PRIVATE/unknown").status_code == 404
    output = capsys.readouterr().out
    assert "PRIVATE" not in output and token not in output
