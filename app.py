"""Tipp den Richtigen – Fussball-Tippspiel (ohne Geld, nur Punkte).

Start:  python app.py   ->  http://localhost:5000
"""
import hmac
import os
import secrets
import time
from datetime import timedelta
from functools import wraps
from urllib.parse import parse_qsl, urlencode

from flask import Flask, jsonify, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash

import config
import crests
import scoring
import services
from db import close_db, connect, get_db, init_db


def secret_key():
    """SECRET_KEY aus der Umgebung – sonst einmal zufällig erzeugen und in der DB merken (Logins bleiben gültig)."""
    if config.SECRET_KEY:
        return config.SECRET_KEY
    conn = connect()
    try:
        row = conn.execute("SELECT payload FROM api_cache WHERE key='app:secret_key'").fetchone()
        if row:
            return row["payload"]
        key = secrets.token_hex(32)
        conn.execute("INSERT INTO api_cache(key, payload, expires_at) VALUES ('app:secret_key', ?, ?) "
                     "ON CONFLICT(key) DO NOTHING", (key, time.time() + 100 * 365 * 86400))
        conn.commit()
        return conn.execute("SELECT payload FROM api_cache WHERE key='app:secret_key'").fetchone()["payload"]
    finally:
        conn.close()


def restore_vercel_path(wsgi_app):
    """Stellt die ursprüngliche Adresse wieder her, die vercel.json als ?__path=... mitschickt.

    Vercel startet je nach Erkennung app.py direkt oder api/index.py. In beiden Fällen kommt
    die Anfrage als /api/index?__path=/... an – ohne diese Korrektur gibt es überall "Not Found".
    """
    def middleware(environ, start_response):
        query = parse_qsl(environ.get("QUERY_STRING", ""), keep_blank_values=True)
        original = next((v for k, v in query if k == "__path"), None)
        if original is not None:
            environ["PATH_INFO"] = "/" + original.lstrip("/")
            environ["QUERY_STRING"] = urlencode([(k, v) for k, v in query if k != "__path"])
        elif environ.get("PATH_INFO", "").rstrip("/") in ("/api/index", "/api/index.py"):
            environ["PATH_INFO"] = "/"
        return wsgi_app(environ, start_response)
    return middleware


app = Flask(__name__)
app.wsgi_app = restore_vercel_path(app.wsgi_app)
app.permanent_session_lifetime = timedelta(days=30)
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("COOKIE_SECURE", "1" if config.SERVERLESS else "0") == "1"  # live nur über https
app.teardown_appcontext(close_db)
init_db().close()
app.config["SECRET_KEY"] = secret_key()
with app.app_context():
    services.remove_demo_fixtures(get_db())

# Echtzeit-Abgleich im Hintergrund (nur mit TheSportsDB – API-Football Free hat nur 100 Requests/Tag).
# Beim Debug-Reloader nur im eigentlichen Server-Prozess starten, nicht doppelt.
_reloader_parent = __name__ == "__main__" and os.environ.get("WERKZEUG_RUN_MAIN") != "true"
if (config.DATA_SOURCE == "thesportsdb" and not config.SERVERLESS
        and os.getenv("BACKGROUND_SYNC", "1") != "0" and not _reloader_parent):
    services.start_background_sync()

LEAGUES_BY_ID = {l["id"]: l for l in config.LEAGUES}


# ---------------------------------------------------------------- Helpers
def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify(error="Bitte zuerst einloggen"), 401
        return fn(*args, **kwargs)
    return wrapper


def is_admin(username):
    return bool(username) and username.lower() in config.ADMIN_USERS


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify(error="Bitte zuerst einloggen"), 401
        user = get_db().execute("SELECT username FROM users WHERE id=?", (session["user_id"],)).fetchone()
        if not user or not is_admin(user["username"]):
            return jsonify(error="Nur für Admins"), 403
        return fn(*args, **kwargs)
    return wrapper


def error(msg, code=400):
    return jsonify(error=msg), code


@app.before_request
def limit_api_requests():
    """Auf Vercel: pro Seitenaufruf nur wenige Anfragen an die Datenquelle (schnelle Antwort, Gratis-Limit)."""
    if config.SERVERLESS and hasattr(services.provider, "set_budget"):
        services.provider.set_budget(4)


# ---------------------------------------------------------------- Seiten
@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/status")
def status():
    return jsonify(demo=config.DEMO_MODE, source=config.DATA_SOURCE, requests_remaining=services.provider.remaining,
                   last_sync=services.BACKGROUND["last_full_sync"], temp_db=config.TEMP_DATABASE)


# ---------------------------------------------------------------- Login
@app.post("/api/register")
def register():
    data = request.get_json(force=True)
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    if not (3 <= len(username) <= 20):
        return error("Benutzername: 3–20 Zeichen")
    if len(password) < 6:
        return error("Passwort: mindestens 6 Zeichen")
    db = get_db()
    if db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
        return error("Benutzername ist schon vergeben")
    now = services.now_utc().isoformat()
    user_id = db.execute("INSERT INTO users(username, password_hash, last_login) VALUES (?,?,?) RETURNING id",
                         (username, generate_password_hash(password), now)).fetchone()[0]
    db.commit()
    session.permanent = True
    session["user_id"] = user_id
    return jsonify(ok=True, new=True)


@app.post("/api/login")
def login():
    data = request.get_json(force=True)
    user = get_db().execute("SELECT * FROM users WHERE username=?", (data.get("username", "").strip(),)).fetchone()
    if not user or not check_password_hash(user["password_hash"], data.get("password", "")):
        return error("Benutzername oder Passwort falsch", 401)
    db = get_db()
    db.execute("UPDATE users SET last_login=? WHERE id=?", (services.now_utc().isoformat(), user["id"]))
    db.commit()
    session.permanent = True
    session["user_id"] = user["id"]
    return jsonify(ok=True, new=False)


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@app.get("/api/me")
@login_required
def me():
    db = get_db()
    services.refresh_results(db, from_request=True)  # neue Endresultate holen + Tipps auswerten
    uid = session["user_id"]
    user = db.execute("SELECT id, username, created_at FROM users WHERE id=?", (uid,)).fetchone()
    if not user:  # Konto gibt es nicht mehr (z. B. neue Datenbank)
        session.clear()
        return error("Bitte zuerst einloggen", 401)
    points = services.user_points(db, uid)
    stats = db.execute(
        """SELECT COUNT(*) total,
                  SUM(CASE WHEN result_type='exact' THEN 1 ELSE 0 END) exact,
                  SUM(CASE WHEN result_type='tendency' THEN 1 ELSE 0 END) tendency
           FROM tips WHERE user_id=? AND points IS NOT NULL""", (uid,)).fetchone()
    # Neu ausgewertete Treffer -> Frontend zeigt die Animation
    new_hits = [dict(r) for r in db.execute(
        """SELECT t.id, t.points, t.result_type, t.tip_home, t.tip_away,
                  f.home_name, f.away_name, f.goals_home, f.goals_away
           FROM tips t JOIN fixtures f ON f.id=t.fixture_id
           WHERE t.user_id=? AND t.points > 0 AND t.seen=0""", (uid,))]
    return jsonify(user=dict(user), is_admin=is_admin(user["username"]), points=points, rank=scoring.rank_for(points),
                   stats=dict(stats), new_hits=new_hits)


@app.post("/api/me/seen")
@login_required
def mark_seen():
    db = get_db()
    db.execute("UPDATE tips SET seen=1 WHERE user_id=? AND points IS NOT NULL", (session["user_id"],))
    db.commit()
    return jsonify(ok=True)


# ---------------------------------------------------------------- Ligen & Spiele
@app.get("/api/leagues")
def leagues():
    return jsonify([{**l, "logo": crests.league_logo(l["id"])} for l in config.LEAGUES])


@app.get("/api/leagues/<int:league_id>/fixtures")
@login_required
def league_fixtures(league_id):
    if league_id not in LEAGUES_BY_ID:
        return error("Unbekannte Liga", 404)
    db = get_db()
    try:
        fixtures = services.sync_league(db, league_id)
    except Exception as exc:  # API down / Limit erreicht -> mit gespeicherten Daten weiter
        app.logger.warning("Sync fehlgeschlagen: %s", exc)
        db.rollback()
        fixtures = [dict(r) for r in db.execute(
            "SELECT * FROM fixtures WHERE league_id=? ORDER BY kickoff DESC LIMIT 20", (league_id,))]
    services.evaluate_tips(db)
    tips = {r["fixture_id"]: dict(r) for r in db.execute(
        "SELECT * FROM tips WHERE user_id=?", (session["user_id"],))}
    for f in fixtures:
        f["tip"] = tips.get(f["id"])
        f["open"] = f["status"] == "NS" and services.parse(f["kickoff"]) > services.now_utc()
        f["live"] = f["status"] in services.LIVE
    loading = (not fixtures and config.DATA_SOURCE == "thesportsdb"
               and (config.SERVERLESS or not services.BACKGROUND["last_full_sync"]))
    return jsonify(league=LEAGUES_BY_ID[league_id], fixtures=fixtures, loading=loading)


# ---------------------------------------------------------------- Tipps
@app.post("/api/tips")
@login_required
def save_tip():
    data = request.get_json(force=True)
    try:
        fixture_id, home, away = int(data["fixture_id"]), int(data["home"]), int(data["away"])
    except (KeyError, TypeError, ValueError):
        return error("Ungültiger Tipp")
    if not (0 <= home <= 20 and 0 <= away <= 20):
        return error("Tore zwischen 0 und 20")
    db = get_db()
    f = db.execute("SELECT * FROM fixtures WHERE id=?", (fixture_id,)).fetchone()
    if not f:
        return error("Spiel nicht gefunden", 404)
    if f["status"] != "NS" or services.parse(f["kickoff"]) <= services.now_utc():
        return error("Tippen nicht mehr möglich – das Spiel hat schon begonnen")
    quote = scoring.quote_for_tip(home, away, f["odd_home"], f["odd_draw"], f["odd_away"])
    db.execute(
        """INSERT INTO tips(user_id, fixture_id, tip_home, tip_away, quote) VALUES (?,?,?,?,?)
           ON CONFLICT(user_id, fixture_id) DO UPDATE SET tip_home=excluded.tip_home,
           tip_away=excluded.tip_away, quote=excluded.quote""",
        (session["user_id"], fixture_id, home, away, quote),
    )
    db.commit()
    return jsonify(ok=True, quote=quote,
                   max_points=round(config.POINTS_EXACT * quote),
                   tendency_points=round(config.POINTS_TENDENCY * quote))


@app.get("/api/tips")
@login_required
def my_tips():
    db = get_db()
    rows = db.execute(
        """SELECT t.*, f.kickoff, f.status, f.elapsed, f.league_id, f.home_name, f.home_logo,
                  f.away_name, f.away_logo, f.goals_home, f.goals_away
           FROM tips t JOIN fixtures f ON f.id=t.fixture_id
           WHERE t.user_id=? ORDER BY f.kickoff DESC LIMIT 100""", (session["user_id"],))
    out = []
    for r in rows:
        league = LEAGUES_BY_ID.get(r["league_id"], {})
        out.append({**dict(r), "league": league.get("name"), "league_code": league.get("code"),
                    "league_logo": crests.league_logo(r["league_id"]) if league else None,
                    "live": r["status"] in services.LIVE})
    return jsonify(out)


# ---------------------------------------------------------------- Rangliste
@app.get("/api/leaderboard")
@login_required
def leaderboard():
    rows = get_db().execute(
        """SELECT u.id, u.username,
                  COALESCE(SUM(t.points),0) AS points,
                  COALESCE(SUM(CASE WHEN t.result_type='exact' THEN 1 ELSE 0 END),0) AS exact,
                  COALESCE(SUM(CASE WHEN t.result_type='tendency' THEN 1 ELSE 0 END),0) AS tendency,
                  COUNT(t.id) AS tips
           FROM users u LEFT JOIN tips t ON t.user_id=u.id
           GROUP BY u.id ORDER BY points DESC, exact DESC, u.username LIMIT 100""").fetchall()
    return jsonify([{**dict(r), "place": i + 1, "rank": scoring.rank_for(r["points"]),
                     "me": r["id"] == session["user_id"]} for i, r in enumerate(rows)])


# ---------------------------------------------------------------- Admin
# Passwörter sind nur als Hash gespeichert und können nicht angezeigt, nur neu gesetzt werden.
@app.get("/api/admin/users")
@admin_required
def admin_users():
    rows = get_db().execute(
        """SELECT u.id, u.username, u.created_at, u.last_login,
                  COUNT(t.id) AS tips, COALESCE(SUM(t.points),0) AS points
           FROM users u LEFT JOIN tips t ON t.user_id=u.id
           GROUP BY u.id ORDER BY u.created_at DESC, u.id DESC""").fetchall()
    return jsonify(users=[{**dict(r), "is_admin": is_admin(r["username"]), "me": r["id"] == session["user_id"]}
                          for r in rows],
                   temp_db=config.TEMP_DATABASE, database="Postgres" if config.DATABASE_URL else "SQLite")


@app.post("/api/admin/users/<int:user_id>/password")
@admin_required
def admin_set_password(user_id):
    password = (request.get_json(force=True) or {}).get("password") or ""
    if len(password) < 6:
        return error("Passwort: mindestens 6 Zeichen")
    db = get_db()
    if not db.execute("SELECT 1 FROM users WHERE id=?", (user_id,)).fetchone():
        return error("Konto nicht gefunden", 404)
    db.execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(password), user_id))
    db.commit()
    return jsonify(ok=True)


@app.delete("/api/admin/users/<int:user_id>")
@admin_required
def admin_delete_user(user_id):
    if user_id == session["user_id"]:
        return error("Das eigene Konto kann hier nicht gelöscht werden")
    db = get_db()
    if not db.execute("SELECT 1 FROM users WHERE id=?", (user_id,)).fetchone():
        return error("Konto nicht gefunden", 404)
    db.execute("DELETE FROM tips WHERE user_id=?", (user_id,))
    db.execute("DELETE FROM users WHERE id=?", (user_id,))
    db.commit()
    return jsonify(ok=True)


# ---------------------------------------------------------------- Regelmässiger Abgleich (Vercel Cron)
@app.route("/api/cron", methods=["GET", "POST"])
def cron():
    """Vercel ruft das automatisch auf (vercel.json). Auch von aussen nutzbar: /api/cron?key=CRON_SECRET"""
    sent = request.headers.get("Authorization", "").removeprefix("Bearer ").strip() or request.args.get("key", "")
    from_vercel = request.headers.get("User-Agent", "").startswith("vercel-cron")
    if config.CRON_SECRET:
        allowed = hmac.compare_digest(sent, config.CRON_SECRET)
    else:  # ohne CRON_SECRET nur der Vercel-eigene Cron (löst nur einen Abgleich aus, nichts Gefährliches)
        allowed = from_vercel
    if not allowed:
        return error("Nicht erlaubt", 403)
    if hasattr(services.provider, "set_budget"):
        services.provider.set_budget(30)
    db = get_db()
    started = time.time()
    services.full_sync(db, deadline=started + 50)
    return jsonify(ok=True, seconds=round(time.time() - started, 1))


# ---------------------------------------------------------------- Nur Demo
@app.post("/api/demo/finish")
@login_required
def demo_finish():
    if not config.DEMO_MODE:
        return error("Nur im Demo-Modus", 403)
    db = get_db()
    n = services.provider.finish_tipped(db, session["user_id"])
    services.evaluate_tips(db)
    return jsonify(finished=n)


@app.get("/api/config")
def public_config():
    return jsonify(points_exact=config.POINTS_EXACT, points_tendency=config.POINTS_TENDENCY,
                   ranks=[{"min": m, "name": n, "icon": i} for m, n, i in config.RANKS],
                   regions=config.REGIONS, default_quote=config.DEFAULT_QUOTE)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
