"""Datenbank ohne ORM: lokal SQLite (Datei), live Postgres (z. B. Neon auf Vercel).

Ist DATABASE_URL (oder POSTGRES_URL) gesetzt, wird Postgres verwendet, sonst die SQLite-Datei.
Der übrige Code schreibt einfaches SQL mit ?-Platzhaltern; die Umwandlung für Postgres passiert hier.
"""
import re
import sqlite3

from flask import g

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at    TEXT DEFAULT CURRENT_TIMESTAMP,
    last_login    TEXT
);

-- Spiele werden aus der API geladen und hier gespeichert
CREATE TABLE IF NOT EXISTS fixtures (
    id          BIGINT PRIMARY KEY,       -- Spiel-ID der Datenquelle
    league_id   INTEGER NOT NULL,
    season      INTEGER,
    round       TEXT,
    kickoff     TEXT NOT NULL,            -- ISO-Zeit in UTC
    status      TEXT NOT NULL,            -- NS, 1H, HT, 2H, FT, AET, PEN, PST ...
    elapsed     INTEGER,
    home_name   TEXT, home_logo TEXT,
    away_name   TEXT, away_logo TEXT,
    goals_home  INTEGER, goals_away INTEGER,
    odd_home    REAL, odd_draw REAL, odd_away REAL,
    updated_at  TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS tips (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    fixture_id  BIGINT NOT NULL REFERENCES fixtures(id),
    tip_home    INTEGER NOT NULL,
    tip_away    INTEGER NOT NULL,
    quote       REAL NOT NULL,            -- Quote beim Abgeben des Tipps
    points      INTEGER,                  -- NULL = noch nicht ausgewertet
    result_type TEXT,                     -- exact | tendency | wrong
    seen        INTEGER DEFAULT 0,        -- Animation schon gezeigt?
    created_at  TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, fixture_id)
);

CREATE TABLE IF NOT EXISTS api_cache (
    key        TEXT PRIMARY KEY,
    payload    TEXT NOT NULL,
    expires_at REAL NOT NULL
);
"""

# Spalten, die in älteren Datenbanken noch fehlen können (werden beim Start ergänzt)
MIGRATIONS = [("users", "last_login", "TEXT")]


def is_postgres():
    return bool(config.DATABASE_URL)


# ---------------------------------------------------------------- Postgres-Adapter
class Row(dict):
    """Zeile, die wie sqlite3.Row funktioniert: row["spalte"], row[0] und dict(row)."""

    def __init__(self, names, values):
        super().__init__(zip(names, values))
        self._values = tuple(values)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


class PgCursor:
    def __init__(self, cur):
        self._cur = cur

    @property
    def rowcount(self):
        return self._cur.rowcount

    def _wrap(self, values):
        return Row([c.name for c in self._cur.description], values)

    def fetchone(self):
        values = self._cur.fetchone()
        return None if values is None else self._wrap(values)

    def fetchall(self):
        return [self._wrap(v) for v in self._cur.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())


def to_postgres(sql):
    """?-Platzhalter -> %s, SQLite-Schema -> Postgres-Schema."""
    sql = sql.replace("%", "%%").replace("?", "%s")
    sql = re.sub(r"INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY", sql)
    return sql


# Erlaubte Zusätze in der Postgres-Adresse. Supabase hängt z. B. "supa=base-pooler.x" an, das psycopg ablehnt.
PG_PARAMS = {"host", "port", "dbname", "user", "password", "sslmode", "sslrootcert", "sslcert", "sslkey", "connect_timeout", "application_name",
             "options", "target_session_attrs", "channel_binding", "gssencmode"}


def clean_url(url):
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k in PG_PARAMS]
    if not any(k == "sslmode" for k, _ in query) and parts.hostname not in (None, "", "localhost", "127.0.0.1"):
        query.append(("sslmode", "require"))  # Cloud-Datenbanken nur verschlüsselt
    return urlunsplit(parts._replace(query=urlencode(query)))


class PgConnection:
    def __init__(self, url):
        import psycopg  # nur nötig, wenn Postgres verwendet wird

        # prepare_threshold=None: nötig für Verbindungs-Pooler (Supabase Port 6543, Neon "-pooler")
        self._conn = psycopg.connect(clean_url(url), autocommit=False, connect_timeout=10, prepare_threshold=None)

    def execute(self, sql, params=()):
        cur = self._conn.cursor()
        cur.execute(to_postgres(sql), tuple(params) if params else None)
        return PgCursor(cur)

    def executescript(self, script):
        for statement in script.split(";"):
            if statement.strip():
                self._conn.execute(to_postgres(statement).replace("%%", "%"))

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()


# ---------------------------------------------------------------- Öffentliche Funktionen
def connect(path=None):
    if is_postgres() and path is None:
        return PgConnection(config.DATABASE_URL)
    conn = sqlite3.connect(path or config.DATABASE, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db():
    if "db" not in g:
        g.db = connect()
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        if _exc is not None and hasattr(db, "rollback"):
            db.rollback()
        db.close()


def _columns(conn, table):
    if isinstance(conn, PgConnection):
        rows = conn.execute("SELECT column_name FROM information_schema.columns WHERE table_name=?", (table,))
        return {r["column_name"] for r in rows}
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}


def init_db(conn=None):
    conn = conn or connect()
    conn.executescript(SCHEMA)
    for table, column, kind in MIGRATIONS:
        if column not in _columns(conn, table):
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
    conn.commit()
    return conn
