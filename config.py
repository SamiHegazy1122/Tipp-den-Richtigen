"""Zentrale Konfiguration: Ligen, Punkte, Ränge, Cache-Zeiten."""
import os

from dotenv import load_dotenv

load_dotenv()

# --- Allgemein -------------------------------------------------------------
SECRET_KEY = os.getenv("SECRET_KEY", "dev-bitte-aendern")
DATABASE = os.getenv("DATABASE", os.path.join(os.path.dirname(__file__), "tippspiel.db"))
TIMEZONE = "Europe/Zurich"

# Ohne API-Key läuft die App im Demo-Modus (Fake-Spiele, zum Entwickeln).
API_FOOTBALL_KEY = os.getenv("API_FOOTBALL_KEY", "").strip()
DEMO_MODE = not API_FOOTBALL_KEY
API_FOOTBALL_URL = "https://v3.football.api-sports.io"

# --- Ligen (IDs von API-Football) -------------------------------------------
# IDs prüfen: GET /leagues?id=203   Wappen liegen lokal in static/crests/leagues/<id>.png
LEAGUES = [
    {"id": 203, "name": "Süper Lig",        "country": "Türkei",          "code": "TUR", "region": "Europa"},
    {"id": 39,  "name": "Premier League",   "country": "England",         "code": "ENG", "region": "Europa"},
    {"id": 61,  "name": "Ligue 1",          "country": "Frankreich",      "code": "FRA", "region": "Europa"},
    {"id": 140, "name": "La Liga",          "country": "Spanien",         "code": "ESP", "region": "Europa"},
    {"id": 207, "name": "Super League",     "country": "Schweiz",         "code": "SUI", "region": "Europa"},
    {"id": 218, "name": "Bundesliga",       "country": "Österreich",      "code": "AUT", "region": "Europa"},
    {"id": 135, "name": "Serie A",          "country": "Italien",         "code": "ITA", "region": "Europa"},
    {"id": 664, "name": "Superliga",        "country": "Kosovo",          "code": "KOS", "region": "Europa"},
    {"id": 179, "name": "Premiership",      "country": "Schottland",      "code": "SCO", "region": "Europa"},
    {"id": 200, "name": "Botola Pro",       "country": "Marokko",         "code": "MAR", "region": "Afrika & Arabien"},
    {"id": 233, "name": "Premier League",   "country": "Ägypten",         "code": "EGY", "region": "Afrika & Arabien"},
    {"id": 307, "name": "Saudi Pro League", "country": "Saudi-Arabien",   "code": "KSA", "region": "Afrika & Arabien"},
]
REGIONS = ["Europa", "Afrika & Arabien"]

# --- Punktesystem -----------------------------------------------------------
# Punkte = round(Basis * Quote des getippten Ausgangs)
POINTS_EXACT = 10      # Resultat komplett richtig (z.B. 2:1 getippt, 2:1 Endstand)
POINTS_TENDENCY = 4    # Nur Sieger/Unentschieden richtig (z.B. 2:1 getippt, 3:0 Endstand)
QUOTE_MIN, QUOTE_MAX = 1.0, 10.0   # Quote wird begrenzt, damit es fair bleibt
DEFAULT_QUOTE = 2.0                # falls die API keine Quote liefert

# --- Ränge (ab Punktzahl) ---------------------------------------------------
RANKS = [
    (0,    "Amateur",          "🥾"),
    (50,   "Regionalliga",     "⚽"),
    (150,  "Challenge League", "🎯"),
    (300,  "Super League",     "🏟️"),
    (600,  "Europa-Profi",     "🌍"),
    (1000, "Champions League", "⭐"),
    (2000, "Legende",          "👑"),
]

# --- Cache (Free Plan = 100 Requests/Tag!) ------------------------------------
CACHE_SEASON = 24 * 3600   # aktuelle Saison einer Liga
CACHE_FIXTURES = 3 * 3600  # anstehende Spiele einer Liga
CACHE_ODDS = 6 * 3600      # Quoten einer Liga
CACHE_LIVE = int(os.getenv("CACHE_LIVE", "120"))  # Live-Resultate (Pro-Plan: 15–30 s)
NEXT_FIXTURES = 15         # wie viele kommende Spiele pro Liga
