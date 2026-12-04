import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import scoring


def test_exakt_richtig_gibt_volle_punkte_mal_quote():
    assert scoring.evaluate(2, 1, 2, 1, quote=2.5) == (25, "exact")


def test_tendenz_richtig_gibt_weniger_punkte():
    assert scoring.evaluate(2, 1, 3, 0, quote=2.5) == (10, "tendency")


def test_unentschieden_tendenz():
    assert scoring.evaluate(1, 1, 2, 2, quote=3.2) == (13, "tendency")


def test_falsch_gibt_null():
    assert scoring.evaluate(2, 0, 0, 1, quote=4.0) == (0, "wrong")


def test_quote_wird_vom_getippten_ausgang_genommen():
    assert scoring.quote_for_tip(0, 2, 1.5, 4.0, 6.0) == 6.0
    assert scoring.quote_for_tip(1, 1, 1.5, 4.0, 6.0) == 4.0


def test_quote_wird_begrenzt_und_hat_default():
    assert scoring.quote_for_tip(0, 1, 1.1, 3.0, 25.0) == 10.0
    assert scoring.quote_for_tip(1, 0, None, None, None) == 2.0


def test_raenge():
    assert scoring.rank_for(0)["name"] == "Amateur"
    r = scoring.rank_for(100)
    assert r["name"] == "Regionalliga" and r["next"]["name"] == "Challenge League"
    assert scoring.rank_for(5000)["next"] is None


def test_api_football_normalize_nimmt_90_minuten_resultat():
    from providers.api_football import ApiFootballProvider
    item = {
        "fixture": {"id": 1, "date": "2026-12-05T19:30:00+00:00", "status": {"short": "PEN", "elapsed": 120}},
        "league": {"id": 200, "season": 2026, "round": "Regular Season - 12"},
        "teams": {"home": {"name": "Raja", "logo": "r.png"}, "away": {"name": "Wydad", "logo": "w.png"}},
        "goals": {"home": 2, "away": 2},
        "score": {"fulltime": {"home": 1, "away": 1}},
    }
    f = ApiFootballProvider._normalize(item)
    assert (f["goals_home"], f["goals_away"], f["status"]) == (1, 1, "PEN")


def test_api_football_normalize_nimmt_lokales_wappen():
    from providers.api_football import ApiFootballProvider
    item = {
        "fixture": {"id": 2, "date": "2026-05-01T18:00:00+00:00", "status": {"short": "NS", "elapsed": None}},
        "league": {"id": 203, "season": 2026, "round": "R1"},
        "teams": {"home": {"id": 645, "name": "Galatasaray", "logo": "https://x/645.png"},
                  "away": {"id": 999999, "name": "Unbekannt", "logo": "https://x/999999.png"}},
        "goals": {"home": None, "away": None},
    }
    f = ApiFootballProvider._normalize(item)
    assert f["home_logo"] == "/static/crests/teams/645.png"
    assert f["away_logo"] == "https://x/999999.png"


def test_alle_demo_vereine_und_ligen_haben_original_wappen():
    import config
    import crests
    from providers.demo import CREST, TEAMS
    assert set(TEAMS) == {l["id"] for l in config.LEAGUES}
    assert all(url.startswith("/static/crests/teams/") for url in CREST.values())
    assert all(crests.league_logo(l["id"]).startswith("/static/crests/leagues/") for l in config.LEAGUES)
