"""Logik zwischen API und Datenbank: Spiele synchronisieren, Live-Updates, Tipps auswerten."""
import logging
import threading
import time
from datetime import datetime, timedelta, timezone

import config
import scoring
from db import connect
from providers import get_provider

log = logging.getLogger("sync")

FINISHED = {"FT", "AET", "PEN"}
LIVE = {"1H", "HT", "2H", "ET", "BT", "P", "LIVE", "INT"}
VOID = {"CANC", "ABD", "AWD", "WO"}  # Tipps werden mit 0 Punkten abgeschlossen

provider = get_provider()

FIELDS = ["id", "league_id", "season", "round", "kickoff", "status", "elapsed", "home_name", "home_logo",
          "away_name", "away_logo", "goals_home", "goals_away", "odd_home", "odd_draw", "odd_away"]


def now_utc():
    return datetime.now(timezone.utc).replace(microsecond=0)


def parse(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def remove_demo_fixtures(db):
    """Mit echten Daten: erfundene Demo-Spiele (und Tipps darauf) aus früheren Testläufen entfernen."""
    if config.DEMO_MODE:
        return 0
    demo = "SELECT id FROM fixtures WHERE round='Demo-Runde'"
    db.execute(f"DELETE FROM tips WHERE fixture_id IN ({demo})")
    n = db.execute("DELETE FROM fixtures WHERE round='Demo-Runde'").rowcount
    db.commit()
    return n


def upsert_fixtures(db, fixtures):
    for f in fixtures:
        row = {k: f.get(k) for k in FIELDS}
        row["kickoff"] = parse(row["kickoff"]).astimezone(timezone.utc).replace(microsecond=0).isoformat()  # einheitlich UTC
        # Quoten nicht mit leeren Werten überschreiben (Live-Endpoint liefert keine Quoten)
        db.execute(
            f"""INSERT INTO fixtures ({",".join(FIELDS)}) VALUES ({",".join("?" * len(FIELDS))})
                ON CONFLICT(id) DO UPDATE SET
                  status=excluded.status, elapsed=excluded.elapsed, kickoff=excluded.kickoff,
                  goals_home=excluded.goals_home, goals_away=excluded.goals_away,
                  home_logo=COALESCE(excluded.home_logo, fixtures.home_logo),
                  away_logo=COALESCE(excluded.away_logo, fixtures.away_logo),
                  odd_home=COALESCE(excluded.odd_home, fixtures.odd_home),
                  odd_draw=COALESCE(excluded.odd_draw, fixtures.odd_draw),
                  odd_away=COALESCE(excluded.odd_away, fixtures.odd_away), updated_at=CURRENT_TIMESTAMP""",
            [row[k] for k in FIELDS],
        )
    db.commit()


def sync_league(db, league_id):
    """Anstehende Spiele laden + laufende Spiele live aktualisieren."""
    if not BACKGROUND["running"]:  # mit Hintergrund-Abgleich nie auf die API warten, nur aus der DB lesen
        upsert_fixtures(db, provider.get_fixtures(league_id))
        refresh_live(db, [league_id])
    since = (now_utc() - timedelta(hours=3)).isoformat()
    return [dict(r) for r in db.execute(
        """SELECT * FROM fixtures WHERE league_id=? AND (kickoff >= ? OR status IN ({}))
           ORDER BY kickoff LIMIT ?""".format(",".join("?" * len(LIVE))),
        (league_id, since, *LIVE, config.NEXT_FIXTURES + 5),
    )]


def refresh_live(db, league_ids):
    """Nur API anfragen, wenn wirklich ein Spiel läuft (spart Requests)."""
    window_start = (now_utc() - timedelta(minutes=150)).isoformat()
    marks = ",".join("?" * len(league_ids))
    running = db.execute(
        f"""SELECT 1 FROM fixtures WHERE league_id IN ({marks}) AND kickoff BETWEEN ? AND ?
            AND status NOT IN ('FT','AET','PEN','PST','CANC') LIMIT 1""",
        (*league_ids, window_start, now_utc().isoformat()),
    ).fetchone()
    if running:
        upsert_fixtures(db, provider.get_live(league_ids))


def update_pending_results(db):
    """Endresultate für getippte Spiele holen, die längst vorbei sein müssten."""
    cutoff = (now_utc() - timedelta(minutes=110)).isoformat()
    ids = [r["id"] for r in db.execute(
        """SELECT DISTINCT f.id FROM tips t JOIN fixtures f ON f.id=t.fixture_id
           WHERE t.points IS NULL AND f.kickoff < ? AND f.status NOT IN ('FT','AET','PEN')""",
        (cutoff,),
    )]
    if ids:
        upsert_fixtures(db, provider.get_by_ids(ids))


def evaluate_tips(db):
    """Alle offenen Tipps von beendeten Spielen auswerten."""
    rows = db.execute(
        """SELECT t.id, t.tip_home, t.tip_away, t.quote, f.status, f.goals_home, f.goals_away
           FROM tips t JOIN fixtures f ON f.id=t.fixture_id WHERE t.points IS NULL"""
    ).fetchall()
    for r in rows:
        if r["status"] in FINISHED and r["goals_home"] is not None:
            points, kind = scoring.evaluate(r["tip_home"], r["tip_away"], r["goals_home"], r["goals_away"], r["quote"])
        elif r["status"] in VOID:
            points, kind = 0, "void"
        else:
            continue
        db.execute("UPDATE tips SET points=?, result_type=? WHERE id=?", (points, kind, r["id"]))
    db.commit()


def refresh_results(db, from_request=False):
    """Endresultate holen und Tipps auswerten (bei Seitenaufrufen nur, wenn kein Hintergrund-Abgleich läuft)."""
    if not (from_request and BACKGROUND["running"]):
        update_pending_results(db)
    evaluate_tips(db)


def user_points(db, user_id):
    return db.execute("SELECT COALESCE(SUM(points),0) FROM tips WHERE user_id=?", (user_id,)).fetchone()[0]


# ---------------------------------------------------------------- Hintergrund-Abgleich
BACKGROUND = {"running": False, "last_full_sync": None}
FULL_SYNC_EVERY = 30 * 60   # alle Ligen neu laden (Spielpläne, Resultate, Quoten)
LIVE_CHECK_EVERY = 90       # laufende Spiele aktualisieren (fragt nur, wenn wirklich ein Spiel läuft)


def full_sync(db, deadline=None):
    # 1. Durchgang: nur Spielpläne -> alle Ligen schnell sichtbar
    # 2. Durchgang: alle gespielten Spieltage für die Quoten (beim ersten Start langsam, danach im Cache)
    for with_odds in (False, True):
        for league in config.LEAGUES:
            if deadline and time.time() > deadline:  # Vercel: Zeitlimit pro Aufruf
                break
            try:
                upsert_fixtures(db, provider.get_fixtures(league["id"], with_odds=with_odds))
            except Exception as exc:  # eine Liga kaputt -> die anderen trotzdem laden
                db.rollback()
                log.warning("Sync %s fehlgeschlagen: %s", league["name"], exc)
    refresh_results(db)
    BACKGROUND["last_full_sync"] = now_utc().isoformat()


def _loop(task, every):
    while True:
        db = connect()
        try:
            task(db)
        except Exception as exc:
            log.warning("Hintergrund-Abgleich: %s", exc)
        finally:
            db.close()
        time.sleep(every)


def _live_task(db):
    refresh_live(db, [l["id"] for l in config.LEAGUES])
    refresh_results(db)


def start_background_sync():
    """Hält alle Ligen in Echtzeit aktuell, ohne dass ein Seitenaufruf auf die API warten muss."""
    if BACKGROUND["running"]:
        return
    BACKGROUND["running"] = True
    # zwei Takte: Spielpläne/Quoten alle 30 Min, Live-Stände alle 90 s (teilen sich das API-Limit)
    threading.Thread(target=_loop, args=(full_sync, FULL_SYNC_EVERY), daemon=True, name="tipp-sync").start()
    threading.Thread(target=_loop, args=(_live_task, LIVE_CHECK_EVERY), daemon=True, name="tipp-live").start()
