from sqlalchemy import create_engine, text

from config.settings import settings

_engine = None


def get_engine():
    global _engine
    if _engine is None:
        _engine = create_engine(settings.DATABASE_URL, echo=settings.DB_ECHO)
    return _engine


class _LazyEngine:
    def __getattr__(self, name):
        return getattr(get_engine(), name)


engine = _LazyEngine()


# Schema setup is idempotent and runs in app.py's lifespan (and can be invoked
# directly via create_all_tables()). Importing this module must stay offline so
# tests and CLI tools work without a live database.