"""Vercel schickt jede Anfrage als /api/index?__path=/... – egal ob app.py oder api/index.py startet."""
import importlib

import pytest


@pytest.fixture(params=["app", "api.index"])
def client(request, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    module = importlib.import_module(request.param)
    return module.app.test_client()


def test_startseite(client):
    assert client.get("/api/index?__path=/").status_code == 200
    assert client.get("/api/index").status_code == 200


def test_api_und_static(client):
    assert client.get("/api/index?__path=/api/status").status_code == 200
    assert client.get("/api/index?__path=/static/css/style.css").status_code == 200


def test_ohne_umleitung(client):
    assert client.get("/").status_code == 200
    assert client.get("/api/index?__path=/gibtsnicht").status_code == 404
