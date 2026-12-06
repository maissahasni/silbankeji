from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings


def _app(tmp_path, monkeypatch, *, demo: bool) -> TestClient:
    monkeypatch.setenv("DATABASE_URL", "sqlite:///" + (tmp_path / "api.db").as_posix())
    monkeypatch.setenv("DEMO_MODE", "true" if demo else "false")
    monkeypatch.setenv("DEMO_HISTORY", "false")
    app = create_app(Settings())
    return TestClient(app)


def test_health_and_public_config(tmp_path, monkeypatch) -> None:
    with _app(tmp_path, monkeypatch, demo=True) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["name"] == "Silbankeji"
        config = client.get("/api/v1/config/public")
        assert config.status_code == 200
        assert config.json() == {
            "name": "Silbankeji",
            "prototypeLabel": "Prototype, simulated money",
            "localeDefault": "arabizi",
        }


def test_demo_wallets_come_from_the_ledger(tmp_path, monkeypatch) -> None:
    with _app(tmp_path, monkeypatch, demo=True) as client:
        body = client.get("/api/v1/demo/wallets")
        assert body.status_code == 200
        payload = body.json()
        assert payload["simulated"] is True
        by_name = {row["displayName"]: row for row in payload["wallets"]}
        assert by_name["Hedi"]["balanceMillimes"] == 80_000
        assert by_name["Fatma"]["balanceMillimes"] == 120_000
        assert by_name["Haj Salem"]["balanceMillimes"] == 40_000
        assert by_name["Yasmine"]["balanceMillimes"] == 0
        assert by_name["Yasmine"]["guardianName"] == "Hedi"
        assert by_name["Yasmine"]["guardianStatus"] == "pending"
        assert by_name["Sami"]["tillMillimes"] == 1_000_000
        assert "+21620000002" not in body.text
        assert by_name["Hedi"]["phone"] == "+216****0002"
        assert payload["campaign"]["remainingMillimes"] == 500_000
        assert len(payload["cashAgents"]) == 3


def test_demo_route_is_hidden_when_demo_mode_is_off(tmp_path, monkeypatch) -> None:
    with _app(tmp_path, monkeypatch, demo=False) as client:
        assert client.get("/api/v1/demo/wallets").status_code == 404
        assert client.get("/api/v1/config/public").status_code == 200
