"""Punktesystem und Ränge – bewusst ohne Flask, damit es einfach testbar ist."""
import config


def tendency(home, away):
    """'1' = Heimsieg, 'X' = Unentschieden, '2' = Auswärtssieg."""
    if home > away:
        return "1"
    if home < away:
        return "2"
    return "X"


def quote_for_tip(tip_home, tip_away, odd_home, odd_draw, odd_away):
    """Quote des getippten Ausgangs (begrenzt auf QUOTE_MIN..QUOTE_MAX)."""
    odds = {"1": odd_home, "X": odd_draw, "2": odd_away}
    q = odds.get(tendency(tip_home, tip_away)) or config.DEFAULT_QUOTE
    return max(config.QUOTE_MIN, min(config.QUOTE_MAX, float(q)))


def evaluate(tip_home, tip_away, goals_home, goals_away, quote):
    """Gibt (punkte, typ) zurück. typ: exact | tendency | wrong."""
    if tip_home == goals_home and tip_away == goals_away:
        return round(config.POINTS_EXACT * quote), "exact"
    if tendency(tip_home, tip_away) == tendency(goals_home, goals_away):
        return round(config.POINTS_TENDENCY * quote), "tendency"
    return 0, "wrong"


def rank_for(points):
    """Aktueller Rang + Fortschritt zum nächsten Rang."""
    current = config.RANKS[0]
    nxt = None
    for i, rank in enumerate(config.RANKS):
        if points >= rank[0]:
            current = rank
            nxt = config.RANKS[i + 1] if i + 1 < len(config.RANKS) else None
    progress = 1.0
    if nxt:
        progress = (points - current[0]) / (nxt[0] - current[0])
    return {
        "name": current[1],
        "icon": current[2],
        "min": current[0],
        "next": {"name": nxt[1], "icon": nxt[2], "min": nxt[0]} if nxt else None,
        "progress": round(progress, 3),
    }
