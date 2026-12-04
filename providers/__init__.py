import config


def get_provider():
    """Datenquelle laut config.DATA_SOURCE: TheSportsDB (Standard), API-Football oder Demo."""
    if config.DATA_SOURCE == "demo":
        from .demo import DemoProvider
        return DemoProvider()
    if config.DATA_SOURCE == "apifootball":
        from .api_football import ApiFootballProvider
        return ApiFootballProvider()
    from .thesportsdb import TheSportsDBProvider
    return TheSportsDBProvider()
