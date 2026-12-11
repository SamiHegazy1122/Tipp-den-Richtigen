## Starten

```bash
python -m venv .venv
.venv\Scripts\activate            # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py                      # -> http://localhost:5000
```

Beim allerersten Start die App ein paar Minuten laufen lassen: Die Spiele sind nach ca. 4 Minuten da, die Quoten nach ca. 30–45 Minuten.

## Live auf Vercel (mit Datenbank für die Logins)

1. Auf [vercel.com](https://vercel.com) mit GitHub anmelden → **Add New → Project** → dieses Repository importieren → **Deploy**.
2. Im Projekt: **Storage → Create Database → Neon (Postgres)** → mit dem Projekt verbinden. Vercel setzt `DATABASE_URL` automatisch, die Tabellen legt die App selbst an.
3. Optional unter **Settings → Environment Variables**: `CRON_SECRET` (beliebiges Passwort) und `SECRET_KEY`. Danach **Redeploy**.

Ab dann wird jeder Push automatisch veröffentlicht. Vercel holt die Spieldaten einmal täglich per Cron (`/api/cron`).
Für aktuellere Live-Resultate z. B. bei [cron-job.org](https://cron-job.org) alle 10 Minuten
`https://<deine-domain>/api/cron?key=<CRON_SECRET>` aufrufen lassen.
