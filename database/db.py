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


# Idempotent schema setup runs whenever the database layer is first imported,
# including direct route imports in tests and background workers.
# from database.migrations import create_tables as _create_tables  # noqa: E402,F401