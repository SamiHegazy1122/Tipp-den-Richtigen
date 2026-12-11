"""Demo-Modus: erzeugt realistische Fake-Spiele, solange kein API-Key gesetzt ist.

So kannst du Frontend, Tippen, Punkte und Animation testen, ohne Requests zu verbrauchen.
"""
import random
from datetime import datetime, timedelta, timezone

import crests
from db import connect

# Echte Vereine der Saison mit ihrer API-Football-ID (= Dateiname des Wappens in static/crests/teams)
TEAMS = {
    39: [  # Premier League (ENG)
        ("Arsenal", 42), ("Liverpool", 40), ("Manchester City", 50), ("Chelsea", 49), ("Manchester United", 33),
        ("Tottenham", 47), ("Newcastle", 34), ("Aston Villa", 66), ("Brighton", 51), ("Everton", 45),
        ("Crystal Palace", 52), ("Fulham", 36),
    ],
    61: [  # Ligue 1 (FRA)
        ("Paris SG", 85), ("Olympique Marseille", 81), ("AS Monaco", 91), ("OGC Nice", 84),
        ("Olympique Lyon", 80), ("LOSC Lille", 79), ("RC Lens", 116), ("Stade Brestois", 106),
        ("FC Lorient", 97), ("Le Havre AC", 111), ("AJ Auxerre", 108), ("Angers SCO", 77),
    ],
    140: [  # La Liga (ESP)
        ("Real Madrid", 541), ("FC Barcelona", 529), ("Atlético Madrid", 530), ("Athletic Club", 531),
        ("Real Sociedad", 548), ("Villarreal", 533), ("Real Betis", 543), ("Sevilla", 536), ("Valencia", 532),
        ("Celta Vigo", 538), ("Getafe", 546), ("Espanyol", 540),
    ],
    207: [  # Super League (SUI)
        ("FC Basel", 551), ("BSC Young Boys", 565), ("FC Zürich", 783), ("Servette FC", 2184),
        ("FC Lugano", 606), ("FC St. Gallen", 1011), ("FC Luzern", 644), ("Grasshoppers", 1013),
        ("FC Sion", 630), ("Lausanne-Sport", 1014), ("FC Thun", 1012), ("FC Winterthur", 2180),
    ],
    218: [  # Bundesliga (AUT)
        ("RB Salzburg", 571), ("Rapid Wien", 781), ("Austria Wien", 601), ("Sturm Graz", 637), ("LASK", 1026),
        ("Wolfsberger AC", 1025), ("TSV Hartberg", 1072), ("SCR Altach", 618), ("SV Ried", 1028),
        ("Grazer AK", 4256),
    ],
    135: [  # Serie A (ITA)
        ("Inter", 505), ("AC Milan", 489), ("Juventus", 496), ("Napoli", 492), ("AS Roma", 497), ("Lazio", 487),
        ("Atalanta", 499), ("Fiorentina", 502), ("Bologna", 500), ("Torino", 503), ("Como", 895),
        ("Genoa", 495),
    ],
    664: [  # Superliga (KOS)
        ("Ballkani", 12733), ("Drita", 14281), ("Prishtina", 680), ("Gjilani", 12772), ("Llapi", 14395),
        ("Malisheva", 15576), ("Dukagjini", 14393), ("Drenica", 14392), ("Feronikeli", 4132),
        ("Vushtrria", 14396),
    ],
    203: [  # Süper Lig (TUR)
        ("Galatasaray", 645), ("Fenerbahçe", 611), ("Beşiktaş", 549), ("Trabzonspor", 998), ("Başakşehir", 564),
        ("Samsunspor", 3603), ("Kasımpaşa", 1004), ("Alanyaspor", 996), ("Gaziantep FK", 3573),
        ("Eyüpspor", 3588), ("Gençlerbirliği", 997), ("Amedspor", 3579),
    ],
    200: [  # Botola Pro (MAR)
        ("Raja Casablanca", 976), ("Wydad Casablanca", 968), ("AS FAR Rabat", 969), ("RS Berkane", 962),
        ("FUS Rabat", 977), ("Hassania Agadir", 973), ("Ittihad Tanger", 974), ("Maghreb Fès", 3453),
        ("Kawkab Marrakech", 971), ("DH El Jadida", 964),
    ],
    233: [  # Premier League (EGY)
        ("Al Ahly", 1577), ("Zamalek", 1040), ("Pyramids FC", 1036), ("Al Masry", 1031),
        ("Al Ittihad Alexandria", 1572), ("Al Mokawloon", 1575), ("Ceramica Cleopatra", 14651),
        ("El Gouna", 1574), ("ENPPI", 1037), ("El Qanah", 13822),
    ],
    307: [  # Saudi Pro League (KSA)
        ("Al-Hilal", 2932), ("Al-Nassr", 2939), ("Al-Ittihad", 2938), ("Al-Ahli", 2929), ("Al-Qadsiah", 2933),
        ("Al-Taawoun", 2936), ("Al-Ettifaq", 2934), ("Al-Fateh", 2931), ("Al-Fayha", 2944), ("Al-Hazem", 2945),
    ],
    179: [  # Premiership (SCO)
        ("Celtic", 247), ("Rangers", 257), ("Aberdeen", 252), ("Hearts", 254), ("Hibernian", 249),
        ("Motherwell", 256), ("Kilmarnock", 250), ("St Mirren", 251), ("Dundee", 253), ("Dundee United", 1386),
    ],
}

CREST = {name: crests.team_logo(team_id) for teams in TEAMS.values() for name, team_id in teams}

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
        teams = [name for name, _ in TEAMS.get(league_id, TEAMS[207])]
        rng.shuffle(teams)
        base = _now().replace(minute=0, second=0, microsecond=0)
        existing = conn.execute("SELECT COUNT(*) FROM fixtures WHERE league_id=?", (league_id,)).fetchone()[0]
        start_id = league_id * 100000 + existing
        slots = [timedelta(minutes=-38), timedelta(hours=3), timedelta(hours=5), timedelta(days=1, hours=2),
                 timedelta(days=1, hours=4), timedelta(days=2, hours=3), timedelta(days=3), timedelta(days=4, hours=1)]
        for n, delta in enumerate(slots[: len(teams) // 2]):
            home, away = teams[2 * n], teams[2 * n + 1]  # jeder Verein spielt nur einmal pro Runde
            o1, ox, o2 = _rand_odds(rng)
            live = n == 0
            conn.execute(
                """INSERT INTO fixtures (id, league_id, season, round, kickoff, status, elapsed,
                   home_name, home_logo, away_name, away_logo, goals_home, goals_away, odd_home, odd_draw, odd_away)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING""",
                (start_id + n, league_id, 2026, "Demo-Runde", _iso(base + delta if not live else _now() + delta),
                 "1H" if live else "NS", 38 if live else None, home, CREST.get(home), away, CREST.get(away),
                 1 if live else None, 0 if live else None, o1, ox, o2),
            )
        conn.commit()

    @staticmethod
    def _fill_crests(conn, league_id):
        """Ältere Demo-Spiele (ohne Wappen gespeichert) nachträglich mit Original-Wappen versehen."""
        for side in ("home", "away"):
            rows = conn.execute(f"SELECT id, {side}_name FROM fixtures WHERE league_id=? AND {side}_logo IS NULL",
                                (league_id,)).fetchall()
            for r in rows:
                if CREST.get(r[1]):
                    conn.execute(f"UPDATE fixtures SET {side}_logo=? WHERE id=?", (CREST[r[1]], r[0]))
        conn.commit()

    def get_fixtures(self, league_id):
        conn = connect()
        if not conn.execute("SELECT 1 FROM fixtures WHERE league_id=? AND status='NS' LIMIT 1", (league_id,)).fetchone():
            self._generate(conn, league_id)
        self._fill_crests(conn, league_id)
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
