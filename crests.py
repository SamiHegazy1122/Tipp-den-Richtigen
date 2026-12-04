"""Original-Wappen von Ligen und Vereinen.

Die Bilder liegen lokal in static/crests (Quelle: API-Football / TheSportsDB),
damit sie auch im Demo-Modus und ohne Internet sofort angezeigt werden.
Dateiname = ID von API-Football, also passen sie direkt zu den Live-Daten.
"""
import json
import os

CRESTS_DIR = os.path.join(os.path.dirname(__file__), "static", "crests")
API_MEDIA = "https://media.api-sports.io/football"


def _local(kind, ident):
    if ident and os.path.exists(os.path.join(CRESTS_DIR, kind, f"{ident}.png")):
        return f"/static/crests/{kind}/{ident}.png"
    return None


def team_logo(team_id, fallback=None):
    """Lokales Wappen, sonst das von der API gelieferte (oder das CDN von API-Football)."""
    return _local("teams", team_id) or fallback or (f"{API_MEDIA}/teams/{team_id}.png" if team_id else None)


def league_logo(league_id):
    return _local("leagues", league_id) or f"{API_MEDIA}/leagues/{league_id}.png"


# TheSportsDB-Team-ID -> API-Football-Team-ID (für die lokalen Wappen)
_TSDB_FILE = os.path.join(CRESTS_DIR, "tsdb_teams.json")
TSDB_TEAMS = json.load(open(_TSDB_FILE, encoding="utf-8")) if os.path.exists(_TSDB_FILE) else {}


def tsdb_team_logo(tsdb_team_id, badge_url=None):
    """Lokales Original-Wappen, sonst das Wappen von TheSportsDB."""
    api_id = TSDB_TEAMS.get(str(tsdb_team_id))
    return _local("teams", api_id) or badge_url or (f"{API_MEDIA}/teams/{api_id}.png" if api_id else None)
