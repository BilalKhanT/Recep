"""Data access layer. SQLAlchemy models, the async engine, and repositories.

ORM rows never leave this package — repositories return domain objects
(tools-and-services.md). The Alembic migrations under ``migrations/`` are the
authoritative schema; the ORM models mirror them for typed access.
"""

from src.db.engine import Database, get_database

__all__ = ["Database", "get_database"]
