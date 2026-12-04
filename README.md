# Tipp den Richtigen ⚽

Fussball-Tippspiel ohne Geld: Liga wählen, Resultate tippen, Punkte sammeln, in der Rangliste aufsteigen.
12 Ligen mit Original-Wappen und echten Spielen in Echtzeit (Daten von [TheSportsDB](https://www.thesportsdb.com), gratis):
Süper Lig (TUR), Premier League (ENG), Ligue 1 (FRA), La Liga (ESP), Super League (SUI), Bundesliga (AUT),
Serie A (ITA), Superliga (KOS), Premiership (SCO), Botola Pro (MAR), Premier League (EGY), Saudi Pro League (KSA).

## Ablauf

1. **Hauptmenü**: oben deine Tippeinsätze (offene, laufende und ausgewertete Tipps mit Punkten), darunter alle Ligen
2. **Liga wählen**: die anstehenden Spiele mit den Wappen beider Vereine, Quoten und Tipp-Eingabe

## Starten

```bash
python -m venv .venv
.venv\Scripts\activate            # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py                      # -> http://localhost:5000
```

Beim allerersten Start die App ein paar Minuten laufen lassen: Die Spiele sind nach ca. 4 Minuten da, die Quoten nach ca. 30–45 Minuten.
