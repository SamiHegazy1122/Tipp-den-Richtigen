"""Demo-Modus: erzeugt realistische Fake-Spiele, solange kein API-Key gesetzt ist.

So kannst du Frontend, Tippen, Punkte und Animation testen, ohne Requests zu verbrauchen.
"""
import random
from datetime import datetime, timedelta, timezone

from db import connect

TEAMS = {
    2:   ["Real Madrid", "FC Barcelona", "Bayern München", "Manchester City", "Paris SG", "Inter", "Arsenal", "Liverpool", "BVB", "Juventus"],
    207: ["FC Basel", "BSC Young Boys", "FC Zürich", "Servette", "FC Lugano", "FC St. Gallen", "FC Luzern", "Grasshoppers", "FC Sion", "FC Winterthur"],
    78:  ["Bayern München", "Borussia Dortmund", "Bayer Leverkusen", "RB Leipzig", "VfB Stuttgart", "Eintracht Frankfurt", "SC Freiburg", "Werder Bremen", "Union Berlin", "VfL Wolfsburg"],
    39:  ["Arsenal", "Liverpool", "Manchester City", "Chelsea", "Manchester United", "Tottenham", "Newcastle", "Aston Villa", "Brighton", "West Ham"],
    140: ["Real Madrid", "FC Barcelona", "Atlético Madrid", "Athletic Club", "Real Sociedad", "Villarreal", "Real Betis", "Sevilla", "Valencia", "Girona"],
    135: ["Inter", "AC Milan", "Juventus", "Napoli", "AS Roma", "Lazio", "Atalanta", "Fiorentina", "Bologna", "Torino"],
    61:  ["Paris SG", "Olympique Marseille", "AS Monaco", "OGC Nice", "Olympique Lyon", "LOSC Lille", "RC Lens", "Stade Rennais", "RC Strasbourg", "Nantes"],
    88:  ["Ajax", "PSV", "Feyenoord", "AZ Alkmaar", "FC Twente", "FC Utrecht", "Sparta Rotterdam", "NEC", "Heerenveen", "Go Ahead Eagles"],
    94:  ["Benfica", "FC Porto", "Sporting CP", "SC Braga", "Vitória SC", "Rio Ave", "Famalicão", "Estoril", "Moreirense", "Casa Pia"],
    200: ["Raja Casablanca", "Wydad Casablanca", "AS FAR Rabat", "RS Berkane", "FUS Rabat", "Maghreb Fès", "Hassania Agadir", "Ittihad Tanger", "MAS Fès", "Olympique Safi"],
    233: ["Al Ahly", "Zamalek", "Pyramids FC", "Al Masry", "Future FC", "Ismaily", "Smouha", "ENPPI", "El Gouna", "Ceramica Cleopatra"],
    202: ["Espérance Tunis", "Club Africain", "Étoile du Sahel", "CS Sfaxien", "US Monastir", "Stade Tunisien", "CA Bizertin", "US Ben Guerdane", "JS Kairouan", "AS Marsa"],
    186: ["MC Alger", "CR Belouizdad", "JS Kabylie", "USM Alger", "CS Constantine", "ES Sétif", "MC Oran", "Paradou AC", "ASO Chlef", "JS Saoura"],
}

FINISHED = {"FT", "AET", "PEN"}


def _now():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.replace(microsecond=0).isoformat()


def _rand_odds(rng):
    """Plausible 1/X/2 Quoten (Buchmacher-Marge ca. 5%)."""
    p_home = rng.uniform(0.2, 0.65)
    p_draw = rng.uniform(0.2, 0.3)
    p_away = max(0.08, 1 - p_home - p_draw)
    total = (p_home + p_draw + p_away) * 1.05
    return tuple(round(total / p, 2) for p in (p_home, p_draw, p_away))


class DemoProvider:
    remaining = "∞ (Demo)"

    def _rows(self, conn, where, params=()):
        return [dict(r) for r in conn.execute(f"SELECT * FROM fixtures WHERE {where}", params)]

    def _generate(self, conn, league_id):
        rng = random.Random(league_id * 7 + _now().toordinal())
        teams = TEAMS.get(league_id, TEAMS[207])[:]
        rng.shuffle(teams)
        base = _now().replace(minute=0, second=0, microsecond=0)
        existing = conn.execute("SELECT COUNT(*) FROM fixtures WHERE league_id=?", (league_id,)).fetchone()[0]
        start_id = league_id * 100000 + existing
        slots = [timedelta(minutes=-38), timedelta(hours=3), timedelta(hours=5), timedelta(days=1, hours=2),
                 timedelta(days=1, hours=4), timedelta(days=2, hours=3), timedelta(days=3), timedelta(days=4, hours=1)]
        for n, delta in enumerate(slots):
            home, away = teams[n % len(teams)], teams[(n + 5) % len(teams)]  # jede Paarung nur einmal
            o1, ox, o2 = _rand_odds(rng)
            live = n == 0
            conn.execute(
                """INSERT OR IGNORE INTO fixtures (id, league_id, season, round, kickoff, status, elapsed,
                   home_name, home_logo, away_name, away_logo, goals_home, goals_away, odd_home, odd_draw, odd_away)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (start_id + n, league_id, 2026, "Demo-Runde", _iso(base + delta if not live else _now() + delta),
                 "1H" if live else "NS", 38 if live else None, home, None, away, None,
                 1 if live else None, 0 if live else None, o1, ox, o2),
            )
        conn.commit()

    def get_fixtures(self, league_id):
        conn = connect()
        if not conn.execute("SELECT 1 FROM fixtures WHERE league_id=? AND status='NS' LIMIT 1", (league_id,)).fetchone():
            self._generate(conn, league_id)
        rows = self._rows(conn, "league_id=?", (league_id,))
        conn.close()
        return rows

    @staticmethod
    def _advance(f):
        """Simuliert ein laufendes Spiel: Minute läuft, ab und zu fällt ein Tor."""
        minutes = int((_now() - datetime.fromisoformat(f["kickoff"])).total_seconds() // 60)
        if minutes < 0 or f["status"] in FINISHED:
            return None
        f["status"] = "FT" if minutes > 105 else ("HT" if 45 <= minutes < 60 else ("1H" if minutes < 45 else "2H"))
        f["elapsed"] = min(90, minutes if minutes < 45 else max(45, minutes - 15))
        f["goals_home"] = f["goals_home"] or 0
        f["goals_away"] = f["goals_away"] or 0
        if f["status"] in ("1H", "2H") and random.random() < 0.08:
            key = "goals_home" if random.random() < 0.55 else "goals_away"
            f[key] += 1
        return f

    def get_live(self, league_ids):
        conn = connect()
        marks = ",".join("?" * len(league_ids))
        rows = self._rows(conn, f"league_id IN ({marks}) AND status NOT IN ('FT','AET','PEN')", tuple(league_ids))
        conn.close()
        return [f for f in map(self._advance, rows) if f]

    def get_by_ids(self, fixture_ids):
        conn = connect()
        marks = ",".join("?" * len(fixture_ids))
        rows = self._rows(conn, f"id IN ({marks})", tuple(fixture_ids))
        conn.close()
        return [f for f in map(self._advance, rows) if f]

    # ---------- Nur Demo: Spiele sofort beenden (zum Testen der Animation) ----------
    def finish_tipped(self, conn, user_id):
        rows = conn.execute(
            """SELECT f.id, t.tip_home, t.tip_away FROM tips t JOIN fixtures f ON f.id=t.fixture_id
               WHERE t.user_id=? AND t.points IS NULL""",
            (user_id,),
        ).fetchall()
        for r in rows:
            roll = random.random()
            if roll < 0.45:                       # Volltreffer
                gh, ga = r["tip_home"], r["tip_away"]
            elif roll < 0.75:                     # richtige Tendenz, anderes Resultat
                diff = r["tip_home"] - r["tip_away"]
                gh = r["tip_home"] + 1
                ga = gh - diff if diff != 0 else gh
            else:                                 # daneben
                gh, ga = random.randint(0, 3), random.randint(0, 3)
            conn.execute(
                "UPDATE fixtures SET status='FT', elapsed=90, goals_home=?, goals_away=? WHERE id=?",
                (gh, ga, r["id"]),
            )
        conn.commit()
        return len(rows)
