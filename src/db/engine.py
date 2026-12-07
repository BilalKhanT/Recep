"""Async SQLAlchemy engine and session management.

The engine and its connection pool are created once per process (in the agent
prewarm or the API lifespan), never per call or per turn (coding-standards.md).
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


class Database:
    """Owns the async engine and session factory for one process."""

    def __init__(self, url: str, *, statement_timeout_s: float = 5.0) -> None:
        # statement_timeout caps runaway queries so a slow query can never
        # blow the voice latency budget (db-design.md).
        self._engine: AsyncEngine = create_async_engine(
            url,
            pool_pre_ping=True,
            pool_size=10,
            max_overflow=5,
            connect_args={
                "server_settings": {
                    "statement_timeout": str(int(statement_timeout_s * 1000)),
                }
            },
        )
        self._sessionmaker = async_sessionmaker(
            self._engine, expire_on_commit=False, class_=AsyncSession
        )

    @asynccontextmanager
    async def session(self) -> AsyncGenerator[AsyncSession]:
        """Yield a session, committing on success and rolling back on error."""

        async with self._sessionmaker() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def ping(self) -> bool:
        """Lightweight readiness check for ``/readyz``."""

        from sqlalchemy import text

        async with self._engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True

    async def dispose(self) -> None:
        await self._engine.dispose()


_database: Database | None = None


def get_database(url: str, *, statement_timeout_s: float = 5.0) -> Database:
    """Return the process-wide Database, creating it on first use."""

    global _database
    if _database is None:
        _database = Database(url, statement_timeout_s=statement_timeout_s)
    return _database
