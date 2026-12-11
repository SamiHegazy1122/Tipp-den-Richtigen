"""Faire 1/X/2-Quoten aus echten Resultaten berechnen (wenn die Datenquelle keine Quoten liefert).

Modell: Jedes Team bekommt eine Angriffs- und eine Abwehrstärke aus seinen letzten Spielen
(Tore pro Spiel im Vergleich zum Liga-Schnitt). Daraus folgen die erwarteten Tore beider Teams,
und mit der Poisson-Verteilung die Wahrscheinlichkeiten für Heimsieg, Unentschieden, Auswärtssieg.
Quote = 1 / Wahrscheinlichkeit, mit kleiner Buchmacher-Marge wie bei echten Quoten.
"""
from collections import defaultdict
from math import exp, factorial

MARGIN = 1.06       # 6 % Marge, wie bei Buchmachern üblich
PRIOR_GAMES = 8     # wenige Spiele -> Stärke wird Richtung Liga-Schnitt gezogen
DAMPING = 0.7       # dämpft Extreme: eine Saisonhälfte sagt nicht alles (näher an echten Quoten)
DRAW_BOOST = 1.12   # Poisson unterschätzt Unentschieden leicht (bekannter Effekt)
MAX_GOALS = 10
MIN_GAMES = 5       # erst ab so vielen Spielen pro Team im Schnitt gibt es Quoten


def team_strengths(results):
    """results: Liste von (heim, auswärts, tore_heim, tore_auswärts) bereits gespielter Partien."""
    if not results:
        return None
    n = len(results)
    teams_count = len({r[0] for r in results} | {r[1] for r in results})
    if 2 * n / teams_count < MIN_GAMES:  # zu wenig Daten -> lieber keine als zufällige Quoten
        return None
    avg_home = sum(r[2] for r in results) / n
    avg_away = sum(r[3] for r in results) / n
    avg = max((avg_home + avg_away) / 2, 0.3)
    scored, conceded, games = defaultdict(float), defaultdict(float), defaultdict(int)
    for home, away, gh, ga in results:
        scored[home] += gh; conceded[home] += ga; games[home] += 1
        scored[away] += ga; conceded[away] += gh; games[away] += 1
    k = PRIOR_GAMES
    teams = {t: {"att": ((scored[t] + k * avg) / ((games[t] + k) * avg)) ** DAMPING,
                 "def": ((conceded[t] + k * avg) / ((games[t] + k) * avg)) ** DAMPING} for t in games}
    return {"teams": teams, "home": max(avg_home, 0.3), "away": max(avg_away, 0.3)}


def _poisson(lam, k):
    return exp(-lam) * lam ** k / factorial(k)


def probabilities(model, home, away):
    neutral = {"att": 1.0, "def": 1.0}
    h, a = model["teams"].get(home, neutral), model["teams"].get(away, neutral)
    lam_h = model["home"] * h["att"] * a["def"]
    lam_a = model["away"] * a["att"] * h["def"]
    p_h = [_poisson(lam_h, i) for i in range(MAX_GOALS + 1)]
    p_a = [_poisson(lam_a, i) for i in range(MAX_GOALS + 1)]
    win = draw = loss = 0.0
    for i, ph in enumerate(p_h):
        for j, pa in enumerate(p_a):
            if i > j:
                win += ph * pa
            elif i == j:
                draw += ph * pa
            else:
                loss += ph * pa
    draw *= DRAW_BOOST
    total = win + draw + loss
    return win / total, draw / total, loss / total


def match_odds(model, home, away):
    """-> {"odd_home", "odd_draw", "odd_away"} oder {} ohne Daten."""
    if not model:
        return {}
    probs = probabilities(model, home, away)
    o1, ox, o2 = (round(min(25.0, max(1.03, 1 / (p * MARGIN))), 2) for p in probs)
    return {"odd_home": o1, "odd_draw": ox, "odd_away": o2}
