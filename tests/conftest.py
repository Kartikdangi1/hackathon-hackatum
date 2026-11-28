import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def educator_client(monkeypatch, tmp_path):
    from vip.server import app

    code = "educator-test-code"
    monkeypatch.setenv("ANAMNESIS_EDUCATOR_CODE", code)
    monkeypatch.setenv("VIP_FAKE", "1")
    monkeypatch.setenv("ANAMNESIS_AUTHORING_DB", str(tmp_path / "authoring.sqlite3"))
    with TestClient(app) as client:
        response = client.post("/api/anamnesis/auth", json={"code": code})
        assert response.status_code == 200
        yield client
