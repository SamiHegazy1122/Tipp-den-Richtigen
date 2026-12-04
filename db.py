"""SQLite-Datenbank (ohne ORM, damit alles gut nachvollziehbar bleibt)."""
import sqlite3

from flask import g

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at    TEXT DEFAULT CURRENT_TIMESTAMP
);

-- Spiele werden aus der API geladen und hier gespeichert
CREATE TABLE IF NOT EXISTS fixtures (
    id          INTEGER PRIMARY KEY,      -- Fixture-ID von API-Football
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
    fixture_id  INTEGER NOT NULL REFERENCES fixtures(id),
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


def get_db():
    if "db" not in g:
        g.db = connect()
    return g.db


def connect(path=None):
    conn = sqlite3.connect(path or config.DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(conn=None):
    conn = conn or connect()
    conn.executescript(SCHEMA)
    conn.commit()
    return conn
