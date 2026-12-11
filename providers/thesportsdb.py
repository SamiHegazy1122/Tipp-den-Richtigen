"""Echte Spielpläne, Resultate und Live-Stände von TheSportsDB – gratis und ohne Anmeldung.

Doku: https://www.thesportsdb.com/free_sports_api
Gratis-Key "123": nur wenige Requests pro Minute -> alles wird in der Tabelle api_cache zwischengespeichert.
Quoten liefert TheSportsDB nicht; sie werden aus den echten Resultaten der letzten Spieltage berechnet (odds.py).
"""
import json
import re
import threading
import time

import requests

import config
import crests
import odds
from db import connect

LEAGUE_BY_TSDB = {l["tsdb"]: l["id"] for l in config.LEAGUES}
TSDB_BY_LEAGUE = {l["id"]: l["tsdb"] for l in config.LEAGUES}

# TheSportsDB verwendet meist dieselben Kürzel wie API-Football, manchmal aber ausgeschriebene Texte
STATUS = {
    "Not Started": "NS", "Match Finished": "FT", "Finished": "FT", "After Extra Time": "AET",
    "After Penalties": "PEN", "Postponed": "PST", "Cancelled": "CANC", "Abandoned": "ABD",
    "Halftime": "HT", "Half Time": "HT", "First Half": "1H", "Second Half": "2H", "Live": "LIVE",
}
FINISHED = {"FT", "AET", "PEN"}

CACHE_SHORT = 30 * 60      # kommende Spieltage: Anspielzeiten/Verschiebungen ändern sich selten
PAST_ROUNDS = 50           # alle gespielten Runden der Saison fliessen in die Quoten-Berechnung
UPCOMING_ROUNDS = 2        # aktuelle + nächste Runde
MIN_INTERVAL = 2.5         # Sekunden zwischen zwei Requests (Gratis-Key: ca. 10 am Stück, dann Pause)


BLOCK_KEY = "tsdb:blocked"  # gespeicherte Sperre nach "zu viele Anfragen"


class RateLimited(RuntimeError):
    pass


class BudgetExhausted(RuntimeError):
    pass


class TheSportsDBProvider:
    remaining = "TheSportsDB (gratis)"

    def __init__(self):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "TippDenRichtigen/1.0"
        self._last_request = 0.0
        self._lock = threading.Lock()  # Hintergrund-Abgleich und Seitenaufrufe teilen sich das Limit
        self._local = threading.local()  # Anfrage-Kontingent pro Seitenaufruf (Vercel)

    # ---------- Hilfsfunktionen ----------
    def set_budget(self, n):
        """Höchstens n echte API-Anfragen für den aktuellen Seitenaufruf (None = unbegrenzt)."""
        self._local.budget = n

    @staticmethod
    def _cache_row(key):
        conn = connect()
        try:
            return conn.execute("SELECT payload, expires_at FROM api_cache WHERE key=?", (key,)).fetchone()
        finally:
            conn.close()

    @staticmethod
    def _cache_store(key, data, ttl):
        conn = connect()
        try:
            conn.execute("INSERT INTO api_cache(key, payload, expires_at) VALUES (?,?,?) "
                         "ON CONFLICT(key) DO UPDATE SET payload=excluded.payload, expires_at=excluded.expires_at",
                         (key, json.dumps(data), time.time() + ttl))
            conn.commit()
        finally:
            conn.close()

    def _get(self, path, params, ttl, cache_only=False):
        key = f"tsdb{path}?{json.dumps(params, sort_keys=True)}"
        row = self._cache_row(key)
        if row and (cache_only or row["expires_at"] > time.time()):
            return json.loads(row["payload"])
        if cache_only:
            return {}
        try:
            data = self._request(path, params)
        except Exception:
            if row:  # Netz weg / Limit erreicht -> lieber alte Daten als gar keine
                return json.loads(row["payload"])
            raise
        self._cache_store(key, data, ttl(data) if callable(ttl) else ttl)
        return data

    def _request(self, path, params):
        budget = getattr(self._local, "budget", None)
        if budget is not None:
            if budget <= 0:
                raise BudgetExhausted("Anfrage-Kontingent für diesen Aufruf aufgebraucht")
            self._local.budget = budget - 1
        blocked = self._cache_row(BLOCK_KEY)  # Sperre gilt für alle Server-Instanzen (in der DB gespeichert)
        if blocked and blocked["expires_at"] > time.time():
            raise RateLimited("TheSportsDB: Limit erreicht, später wieder")
        with self._lock:
            for attempt in range(1 if config.SERVERLESS else 4):
                wait = (0.3 if config.SERVERLESS else MIN_INTERVAL) - (time.time() - self._last_request)
                if wait > 0:
                    time.sleep(wait)
                self._last_request = time.time()
                res = self.session.get(f"{config.THESPORTSDB_URL}/{path}", params=params, timeout=10)
                if res.status_code == 429:  # Limit erreicht -> so lange warten, wie der Server sagt
                    retry = res.headers.get("Retry-After", "")
                    pause = min(180, int(retry) + 2) if retry.isdigit() else 30 * (attempt + 1)
                    if config.SERVERLESS:  # auf Vercel nicht warten, sondern Sperre merken
                        self._cache_store(BLOCK_KEY, {}, pause)
                        break
                    time.sleep(pause)
                    continue
                res.raise_for_status()
                return res.json() or {}
        raise RateLimited("TheSportsDB: zu viele Anfragen, bitte kurz warten")

    def _next(self, tsdb_id):
        """Nächstes Spiel der Liga -> (Saison, aktuelle Runde). Spart eine eigene Saison-Anfrage."""
        data = self._get("eventsnextleague.php", {"id": tsdb_id}, CACHE_SHORT)
        events = [e for e in data.get("events") or [] if str(e.get("intRound") or "").isdigit()]
        if not events:
            return None, None
        first = min(events, key=lambda e: int(e["intRound"]))
        return first.get("strSeason"), int(first["intRound"])

    def _round(self, tsdb_id, season, rnd, cache_only=False):
        def ttl(data):  # komplett gespielte Runden ändern sich nicht mehr
            events = data.get("events") or []
            done = events and all(self._status(e) in FINISHED or self._status(e) in {"PST", "CANC", "ABD"} for e in events)
            return config.CACHE_DONE_ROUND if done else CACHE_SHORT
        data = self._get("eventsround.php", {"id": tsdb_id, "r": rnd, "s": season}, ttl, cache_only)
        return data.get("events") or []

    @staticmethod
    def _status(e):
        if (e.get("strPostponed") or "").lower() == "yes":
            return "PST"
        raw = (e.get("strStatus") or "NS").strip()
        return STATUS.get(raw, raw.upper() if len(raw) <= 4 else "NS")

    @staticmethod
    def _int(value):
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    def _normalize(self, e):
        status = self._status(e)
        ts = e.get("strTimestamp") or f"{e.get('dateEvent')}T{e.get('strTime') or '00:00:00'}"
        if not re.search(r"(Z|[+-]\d\d:?\d\d)$", ts):
            ts += "+00:00"  # TheSportsDB liefert UTC
        progress = re.match(r"\d+", str(e.get("strProgress") or ""))
        not_started = status in {"NS", "PST", "CANC", "TBD"}
        season = str(e.get("strSeason") or "")[:4]
        return {
            "id": int(e["idEvent"]),
            "league_id": LEAGUE_BY_TSDB.get(self._int(e.get("idLeague"))),
            "season": int(season) if season.isdigit() else None,
            "round": f"{e['intRound']}. Spieltag" if e.get("intRound") else None,
            "kickoff": ts,
            "status": status,
            "elapsed": int(progress.group()) if progress else None,
            "home_name": e.get("strHomeTeam"),
            "home_logo": crests.tsdb_team_logo(e.get("idHomeTeam"), e.get("strHomeTeamBadge")),
            "away_name": e.get("strAwayTeam"),
            "away_logo": crests.tsdb_team_logo(e.get("idAwayTeam"), e.get("strAwayTeamBadge")),
            "goals_home": None if not_started else self._int(e.get("intHomeScore")),
            "goals_away": None if not_started else self._int(e.get("intAwayScore")),
        }

    # ---------- Öffentliche Methoden (gleiche Schnittstelle wie ApiFootballProvider) ----------
    def get_fixtures(self, league_id, with_odds=True):
        """Spiele der aktuellen und der nächsten Spieltage, mit berechneten Quoten.

        with_odds=False lädt keine vergangenen Spieltage nach (schneller erster Abgleich);
        was davon schon im Cache liegt, wird trotzdem für die Quoten genutzt.
        """
        tsdb_id = TSDB_BY_LEAGUE[league_id]
        season, rnd = self._next(tsdb_id)
        if not season or rnd is None:
            return []  # Saisonpause
        # Erster Durchgang: nur die aktuelle Runde frisch laden, alles andere aus dem Cache (falls vorhanden)
        upcoming = [e for i, r in enumerate(range(rnd, rnd + UPCOMING_ROUNDS))
                    for e in self._round(tsdb_id, season, r, cache_only=not with_odds and i > 0)]
        past = []
        for r in range(rnd - 1, max(0, rnd - PAST_ROUNDS - 1), -1):  # neueste zuerst
            try:
                past += self._round(tsdb_id, season, r, cache_only=not with_odds)
            except (RateLimited, BudgetExhausted):
                with_odds = False  # Rest beim nächsten Mal, bis dahin nur aus dem Cache
                past += self._round(tsdb_id, season, r, cache_only=True)
        past.sort(key=lambda e: e.get("strTimestamp") or "")

        fixtures = [self._normalize(e) for e in past[-12:] + upcoming]
        results = [(f["home_name"], f["away_name"], f["goals_home"], f["goals_away"])
                   for f in map(self._normalize, past + upcoming)
                   if f["status"] in FINISHED and f["goals_home"] is not None]
        model = odds.team_strengths(results)
        for f in fixtures:
            f.update(odds.match_odds(model, f["home_name"], f["away_name"]))
        return [f for f in fixtures if f["league_id"]]

    def get_live(self, league_ids):
        """Alle laufenden Spiele weltweit mit 1 Request, gefiltert auf unsere Ligen."""
        wanted = {TSDB_BY_LEAGUE[i] for i in league_ids if i in TSDB_BY_LEAGUE}
        data = self._get("livescore.php", {}, config.CACHE_LIVE)
        live = [e for e in data.get("livescore") or []
                if e.get("strSport") == "Soccer" and self._int(e.get("idLeague")) in wanted]
        return [self._normalize(e) for e in live]

    def get_by_ids(self, fixture_ids):
        """Endresultate einzelner Spiele (für Tipps, deren Spiel vorbei sein müsste)."""
        out = []
        for fid in fixture_ids:
            data = self._get("lookupevent.php", {"id": fid}, config.CACHE_LIVE)
            out += [self._normalize(e) for e in data.get("events") or [] if str(e.get("idEvent")) == str(fid)]
        return [f for f in out if f["league_id"]]
