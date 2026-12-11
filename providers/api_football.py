"""Live-Daten von API-Football (api-sports.io).

Free Plan: 100 Requests/Tag -> alles wird in der Tabelle api_cache zwischengespeichert.
Doku: https://www.api-football.com/documentation-v3
"""
import json
import time

import requests

import config
import crests
from db import connect

FINISHED_AET = {"AET", "PEN"}


class ApiFootballProvider:
    def __init__(self, key=config.API_FOOTBALL_KEY):
        self.session = requests.Session()
        self.session.headers["x-apisports-key"] = key
        self.remaining = None  # verbleibende Requests heute (aus Header)

    # ---------- Hilfsfunktionen ----------
    def _get(self, path, params, ttl):
        key = f"{path}?{json.dumps(params, sort_keys=True)}"
        conn = connect()
        row = conn.execute("SELECT payload, expires_at FROM api_cache WHERE key=?", (key,)).fetchone()
        if row and row["expires_at"] > time.time():
            conn.close()
            return json.loads(row["payload"])

        res = self.session.get(f"{config.API_FOOTBALL_URL}{path}", params=params, timeout=15)
        res.raise_for_status()
        self.remaining = res.headers.get("x-ratelimit-requests-remaining", self.remaining)
        data = res.json()
        if data.get("errors"):
            conn.close()
            raise RuntimeError(f"API-Football Fehler: {data['errors']}")

        conn.execute(
            "INSERT INTO api_cache(key, payload, expires_at) VALUES (?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET payload=excluded.payload, expires_at=excluded.expires_at",
            (key, json.dumps(data["response"]), time.time() + ttl),
        )
        conn.commit()
        conn.close()
        return data["response"]

    def current_season(self, league_id):
        resp = self._get("/leagues", {"id": league_id, "current": "true"}, config.CACHE_SEASON)
        if not resp:
            return None
        return resp[0]["seasons"][0]["year"]

    @staticmethod
    def _normalize(item):
        fx, teams, goals = item["fixture"], item["teams"], item["goals"]
        status = fx["status"]["short"]
        gh, ga = goals["home"], goals["away"]
        # Bei Verlängerung/Penaltys zählt für den Tipp das Resultat nach 90 Minuten
        if status in FINISHED_AET and item.get("score", {}).get("fulltime", {}).get("home") is not None:
            gh, ga = item["score"]["fulltime"]["home"], item["score"]["fulltime"]["away"]
        return {
            "id": fx["id"],
            "league_id": item["league"]["id"],
            "season": item["league"]["season"],
            "round": item["league"].get("round"),
            "kickoff": fx["date"],
            "status": status,
            "elapsed": fx["status"].get("elapsed"),
            "home_name": teams["home"]["name"],
            "home_logo": crests.team_logo(teams["home"].get("id"), teams["home"]["logo"]),
            "away_name": teams["away"]["name"],
            "away_logo": crests.team_logo(teams["away"].get("id"), teams["away"]["logo"]),
            "goals_home": gh,
            "goals_away": ga,
        }

    # ---------- Öffentliche Methoden ----------
    def get_fixtures(self, league_id):
        """Anstehende Spiele inkl. Quoten (1 / X / 2)."""
        season = self.current_season(league_id)
        if season is None:
            return []
        resp = self._get(
            "/fixtures",
            {"league": league_id, "season": season, "next": config.NEXT_FIXTURES},
            config.CACHE_FIXTURES,
        )
        fixtures = [self._normalize(i) for i in resp]
        odds = self.get_odds(league_id, season)
        for f in fixtures:
            f.update(odds.get(f["id"], {}))
        return fixtures

    def get_odds(self, league_id, season):
        """Quoten 'Match Winner' (bet=1) für die Liga -> {fixture_id: {...}}."""
        result = {}
        try:
            resp = self._get("/odds", {"league": league_id, "season": season, "bet": 1}, config.CACHE_ODDS)
        except Exception:  # Quoten sind "nice to have"
            return result
        for item in resp:
            for bookmaker in item.get("bookmakers", [])[:1]:
                for bet in bookmaker.get("bets", []):
                    values = {v["value"]: float(v["odd"]) for v in bet["values"]}
                    result[item["fixture"]["id"]] = {
                        "odd_home": values.get("Home"),
                        "odd_draw": values.get("Draw"),
                        "odd_away": values.get("Away"),
                    }
        return result

    def get_live(self, league_ids):
        """Alle Live-Spiele der angegebenen Ligen mit 1 Request."""
        ids = "-".join(str(i) for i in sorted(set(league_ids)))
        resp = self._get("/fixtures", {"live": ids}, config.CACHE_LIVE)
        return [self._normalize(i) for i in resp]

    def get_by_ids(self, fixture_ids):
        """Bis zu 20 Spiele auf einmal (für Endresultate)."""
        out = []
        ids = list(fixture_ids)
        for i in range(0, len(ids), 20):
            chunk = "-".join(str(x) for x in ids[i:i + 20])
            out += [self._normalize(x) for x in self._get("/fixtures", {"ids": chunk}, config.CACHE_LIVE)]
        return out
