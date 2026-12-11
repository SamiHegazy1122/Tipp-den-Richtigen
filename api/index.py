"""Einstieg für Vercel: alle Adressen werden per vercel.json hierher umgeleitet.

Die Pfad-Korrektur (?__path=...) steckt in app.py selbst, damit sie auch greift,
wenn Vercel app.py direkt als Flask-Einstieg startet.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app  # noqa: E402,F401
