# Tipp den Richtigen ⚽

Fussball-Tippspiel ohne Geld: Liga wählen, Resultate tippen, Punkte sammeln, in der Rangliste aufsteigen.
12 Ligen mit Original-Wappen und echten Spielen in Echtzeit (Daten von [TheSportsDB](https://www.thesportsdb.com), gratis):
Süper Lig (TUR), Premier League (ENG), Ligue 1 (FRA), La Liga (ESP), Super League (SUI), Bundesliga (AUT),
Serie A (ITA), Superliga (KOS), Premiership (SCO), Botola Pro (MAR), Premier League (EGY), Saudi Pro League (KSA).

## Ablauf

1. **Hauptmenü**: oben deine Tippeinsätze (offene, laufende und ausgewertete Tipps mit Punkten), darunter alle Ligen
2. **Liga wählen**: die anstehenden Spiele mit den Wappen beider Vereine, Quoten und Tipp-Eingabe

## Wappen

Liga- und Vereinswappen liegen lokal in `static/crests/` (`leagues/<liga-id>.png`, `teams/<team-id>.png`).
Die Dateinamen sind die IDs von API-Football; `static/crests/tsdb_teams.json` ordnet die Vereine von TheSportsDB zu.
Fehlt ein Wappen lokal (z. B. neu aufgestiegener Verein), nimmt die App das Wappen, das die Datenquelle mitliefert.

## Starten

```bash
python -m venv .venv
.venv\Scripts\activate            # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py                      # -> http://localhost:5000
```

## Echtzeit-Daten

Standardmässig holt die App **echte Spielpläne, Resultate und Live-Stände** von TheSportsDB – ohne Anmeldung, ohne Key:

- Ein Hintergrund-Abgleich lädt alle 12 Ligen und hält sie aktuell: Spielpläne alle 30 Minuten,
  Live-Stände alle 90 Sekunden (nur wenn gerade ein Spiel läuft). Seitenaufrufe warten nie auf die API.
- **Erster Start:** Der Gratis-Zugang erlaubt nur wenige Anfragen pro Minute. Die Spielpläne aller Ligen
  sind nach ein paar Minuten da, die Quoten nach und nach (bis ca. 45 Minuten). Danach liegt alles im Cache
  (`tippspiel.db`) und ein Neustart ist sofort bereit.
- **Quoten:** TheSportsDB liefert keine Wettquoten. Die App berechnet faire 1/X/2-Quoten aus allen Resultaten
  der laufenden Saison (Poisson-Modell in `odds.py`). Ohne genug Daten gilt die Standard-Quote 2.0.
- Alte Demo-Testspiele werden beim Start automatisch aus der Datenbank entfernt.

### Andere Datenquellen (`.env`)

| Einstellung | Wirkung |
|---|---|
| `DATA_SOURCE=thesportsdb` | Standard: echte Daten, gratis |
| `API_FOOTBALL_KEY=...` | API-Football statt TheSportsDB (mit echten Buchmacher-Quoten). Achtung: Free Plan = 100 Requests/Tag |
| `THESPORTSDB_KEY=...` | eigener (Premium-)Key von TheSportsDB: mehr Anfragen pro Minute, schnellerer Erst-Abgleich |
| `DATA_SOURCE=demo` | erfundene Testspiele + Button "Getippte Spiele jetzt beenden" zum Testen der Animation |

## Punktesystem

| Fall | Punkte |
|---|---|
| Resultat exakt richtig (2:1 getippt, 2:1 Endstand) | 10 × Quote |
| Nur Tendenz richtig (2:1 getippt, 3:0 Endstand) | 4 × Quote |
| Falsch | 0 |

- Quote = Quote des getippten Ausgangs (1 / X / 2) **beim Abgeben** des Tipps, begrenzt auf 1.0–10.0
- Gewertet wird das Resultat nach 90 Minuten
- Ränge: Amateur → Regionalliga (50) → Challenge League (150) → Super League (300) → Europa-Profi (600) → Champions League (1000) → Legende (2000)

Alles anpassbar in `config.py`.

## Aufbau

```
app.py                 Flask-Routen (REST-API + Seite)
config.py              Ligen, Punkte, Ränge, Cache-Zeiten
crests.py              Pfade der Original-Wappen (lokal, sonst API-Football)
db.py                  SQLite-Schema (users, fixtures, tips, api_cache)
scoring.py             Punkte + Ränge (ohne Flask, gut testbar)
services.py            Spiele synchronisieren, Live-Update, Tipps auswerten
providers/
  api_football.py      echte Live-Daten
  demo.py              Fake-Daten für Entwicklung
templates/index.html   Single-Page-App
static/css/style.css   blaues Design
static/js/app.js       Frontend (Vanilla JS) + Konfetti-Animation
tests/                 pytest
```

## API

| Methode | Pfad | Zweck |
|---|---|---|
| POST | `/api/register`, `/api/login`, `/api/logout` | Konto |
| GET | `/api/me` | Punkte, Rang, neue Treffer (für Animation) |
| GET | `/api/leagues` | Ligen |
| GET | `/api/leagues/<id>/fixtures` | Spiele + Quoten + eigene Tipps |
| POST | `/api/tips` | Tipp speichern `{fixture_id, home, away}` |
| GET | `/api/tips` | Meine Tipps |
| GET | `/api/leaderboard` | Rangliste |

## Ideen für danach

- Tipp-Gruppen mit Freunden (eigene Rangliste pro Gruppe)
- Spieltag-Sieger und Wochen-Highscore
- Push-Benachrichtigung bei Tor in einem getippten Spiel
- Hintergrund-Job (z.B. APScheduler) statt Auswertung beim Seitenaufruf
- Deployment (Render, Railway oder Fly.io)

Tests: `python -m pytest`
