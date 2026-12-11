"""Vercel startet app.py direkt (Flask ohne Umleitungen). Alte /api/index-Adressen bleiben nutzbar."""
import pytest


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from app import app
    return app.test_client()


def test_direkte_adressen(client):
    assert client.get("/").status_code == 200
    assert client.get("/api/status").status_code == 200
    assert client.get("/static/css/style.css").status_code == 200


def test_alte_umleitung_funktioniert_noch(client):
    assert client.get("/api/index").status_code == 200
    assert client.get("/api/index?__path=/api/status").status_code == 200
    assert client.get("/api/index?__path=/gibtsnicht").status_code == 404
