"""Zentrale Konfiguration: Ligen, Punkte, Ränge, Cache-Zeiten."""
import os

from dotenv import load_dotenv

load_dotenv()

# --- Allgemein -------------------------------------------------------------
SECRET_KEY = os.getenv("SECRET_KEY", "").strip()  # leer = wird einmalig erzeugt und in der DB gespeichert
DATABASE = os.getenv("DATABASE", os.path.join(os.path.dirname(__file__), "tippspiel.db"))
# Live (Vercel + Neon): Postgres-Verbindung. Leer = lokale SQLite-Datei (DATABASE).
def _find_database_url():
    """Postgres-Adresse suchen: eigene Variable, Neon (POSTGRES_URL) oder Supabase über Vercel.
    Vercel setzt bei Supabase/Neon je nach Einstellung einen Präfix davor, z. B. STORAGE_POSTGRES_URL."""
    for name in ("DATABASE_URL", "POSTGRES_URL"):
        if os.getenv(name, "").strip():
            return os.getenv(name).strip()
    for suffix in ("_DATABASE_URL", "_POSTGRES_URL", "_POSTGRES_URL_NON_POOLING"):
        for name, value in sorted(os.environ.items()):
            if name.endswith(suffix) and value.strip().startswith("postgres"):
                return value.strip()
    return ""


DATABASE_URL = _find_database_url()
# Auf Vercel läuft jede Anfrage einzeln (kein Dauer-Prozess) -> Abgleich passiert bei Seitenaufrufen + Cron
SERVERLESS = bool(os.getenv("VERCEL"))
# Ohne Postgres auf Vercel: SQLite nach /tmp (einziger beschreibbarer Ort). Daten gehen dort verloren -> Hinweis im Frontend.
if SERVERLESS and not DATABASE_URL and not os.getenv("DATABASE"):
    DATABASE = "/tmp/tippspiel.db"
TEMP_DATABASE = SERVERLESS and not DATABASE_URL
CRON_SECRET = os.getenv("CRON_SECRET", "").strip()
# Admins: Benutzernamen mit Komma getrennt, z. B. ADMIN_USERS=Sami. Nur sie sehen den Admin-Tab.
ADMIN_USERS = {n.strip().lower() for n in os.getenv("ADMIN_USERS", "").split(",") if n.strip()}
TIMEZONE = "Europe/Zurich"

# Datenquelle für Spiele und Resultate:
#   "thesportsdb"  echte Spielpläne, Resultate und Live-Stände – gratis, ohne Anmeldung (Standard)
#   "apifootball"  API-Football, braucht API_FOOTBALL_KEY (wird automatisch genommen, wenn ein Key gesetzt ist)
#   "demo"         erfundene Testspiele zum Entwickeln
API_FOOTBALL_KEY = os.getenv("API_FOOTBALL_KEY", "").strip()
API_FOOTBALL_URL = "https://v3.football.api-sports.io"
DATA_SOURCE = os.getenv("DATA_SOURCE", "apifootball" if API_FOOTBALL_KEY else "thesportsdb").strip().lower()
DEMO_MODE = DATA_SOURCE == "demo"

# TheSportsDB: "123" ist der öffentliche Gratis-Key (nur wenige Requests pro Minute, darum Hintergrund-Abgleich).
THESPORTSDB_KEY = os.getenv("THESPORTSDB_KEY", "123").strip()
THESPORTSDB_URL = f"https://www.thesportsdb.com/api/v1/json/{THESPORTSDB_KEY}"

# --- Ligen (IDs von API-Football) -------------------------------------------
# id = Liga-ID von API-Football (Wappen: static/crests/leagues/<id>.png), tsdb = Liga-ID von TheSportsDB
LEAGUES = [
    {"id": 203, "name": "Süper Lig",        "country": "Türkei",          "code": "TUR", "tsdb": 4339, "region": "Europa"},
    {"id": 39,  "name": "Premier League",   "country": "England",         "code": "ENG", "tsdb": 4328, "region": "Europa"},
    {"id": 61,  "name": "Ligue 1",          "country": "Frankreich",      "code": "FRA", "tsdb": 4334, "region": "Europa"},
    {"id": 140, "name": "La Liga",          "country": "Spanien",         "code": "ESP", "tsdb": 4335, "region": "Europa"},
    {"id": 207, "name": "Super League",     "country": "Schweiz",         "code": "SUI", "tsdb": 4675, "region": "Europa"},
    {"id": 218, "name": "Bundesliga",       "country": "Österreich",      "code": "AUT", "tsdb": 4621, "region": "Europa"},
    {"id": 135, "name": "Serie A",          "country": "Italien",         "code": "ITA", "tsdb": 4332, "region": "Europa"},
    {"id": 664, "name": "Superliga",        "country": "Kosovo",          "code": "KOS", "tsdb": 4968, "region": "Europa"},
    {"id": 179, "name": "Premiership",      "country": "Schottland",      "code": "SCO", "tsdb": 4330, "region": "Europa"},
    {"id": 200, "name": "Botola Pro",       "country": "Marokko",         "code": "MAR", "tsdb": 4520, "region": "Afrika & Arabien"},
    {"id": 233, "name": "Premier League",   "country": "Ägypten",         "code": "EGY", "tsdb": 4829, "region": "Afrika & Arabien"},
    {"id": 307, "name": "Saudi Pro League", "country": "Saudi-Arabien",   "code": "KSA", "tsdb": 4668, "region": "Afrika & Arabien"},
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
CACHE_LIVE = int(os.getenv("CACHE_LIVE", "90"))   # Live-Resultate (API-Football Free: besser 120)
CACHE_DONE_ROUND = 60 * 24 * 3600                 # TheSportsDB: abgeschlossene Spieltage ändern sich nicht
NEXT_FIXTURES = 25         # wie viele kommende Spiele pro Liga
