"""Einstieg für Vercel: alle Adressen werden per vercel.json hierher umgeleitet.

Die ursprüngliche Adresse kommt als ?__path=... mit, weil Vercel der App sonst
je nach Laufzeit nur "/api/index" übergibt (Folge: "Not Found" auf jeder Seite).
"""
import os
import sys
from urllib.parse import parse_qsl, urlencode

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app as flask_app  # noqa: E402


def restore_path(wsgi_app):
    def middleware(environ, start_response):
        query = parse_qsl(environ.get("QUERY_STRING", ""), keep_blank_values=True)
        original = next((v for k, v in query if k == "__path"), None)
        if original is not None:
            environ["PATH_INFO"] = "/" + original.lstrip("/")
            environ["QUERY_STRING"] = urlencode([(k, v) for k, v in query if k != "__path"])
        elif environ.get("PATH_INFO", "").rstrip("/") in ("/api/index", "/api/index.py"):
            environ["PATH_INFO"] = "/"
        return wsgi_app(environ, start_response)
    return middleware


flask_app.wsgi_app = restore_path(flask_app.wsgi_app)
app = flask_app
