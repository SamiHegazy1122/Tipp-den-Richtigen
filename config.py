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
# IDs prüfen: GET /leagues?country=Morocco  bzw. /leagues?id=200
LEAGUES = [
    # Europa
    {"id": 2,   "name": "Champions League", "country": "Europa",      "region": "Europa"},
    {"id": 207, "name": "Super League",     "country": "Schweiz",     "region": "Europa"},
    {"id": 78,  "name": "Bundesliga",       "country": "Deutschland", "region": "Europa"},
    {"id": 39,  "name": "Premier League",   "country": "England",     "region": "Europa"},
    {"id": 140, "name": "La Liga",          "country": "Spanien",     "region": "Europa"},
    {"id": 135, "name": "Serie A",          "country": "Italien",     "region": "Europa"},
    {"id": 61,  "name": "Ligue 1",          "country": "Frankreich",  "region": "Europa"},
    {"id": 88,  "name": "Eredivisie",       "country": "Niederlande", "region": "Europa"},
    {"id": 94,  "name": "Primeira Liga",    "country": "Portugal",    "region": "Europa"},
    # Nordafrika
    {"id": 200, "name": "Botola Pro",       "country": "Marokko",     "region": "Nordafrika"},
    {"id": 233, "name": "Premier League",   "country": "Ägypten",     "region": "Nordafrika"},
    {"id": 202, "name": "Ligue 1",          "country": "Tunesien",    "region": "Nordafrika"},
    {"id": 186, "name": "Ligue 1",          "country": "Algerien",    "region": "Nordafrika"},
]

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
