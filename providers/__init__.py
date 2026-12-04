import config


def get_provider():
    """Live-API, wenn ein Key gesetzt ist – sonst Demo-Daten."""
    if config.DEMO_MODE:
        from .demo import DemoProvider
        return DemoProvider()
    from .api_football import ApiFootballProvider
    return ApiFootballProvider()
