"""
ingestion/resilience/connection_pool.py

Connection pool wrappers for asyncpg (Postgres/TimescaleDB) and aiohttp (HTTP).
Both use the underlying library's pool implementations, with sane defaults.
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, AsyncIterator


@dataclass
class PostgresPool:
    """Async wrapper around asyncpg.create_pool.

    Usage:
        pool = PostgresPool(dsn="postgresql://user:pass@timescaledb:5432/soc")
        await pool.start()
        async with pool.acquire() as conn:
            await conn.execute("INSERT INTO ...")
        await pool.stop()
    """
    dsn: str
    min_size: int = 5
    max_size: int = 50
    max_inactive_connection_lifetime: float = 300.0  # 5 min
    command_timeout: float = 30.0
    _pool: Any = field(default=None, repr=False)

    async def start(self) -> None:
        import asyncpg
        self._pool = await asyncpg.create_pool(
            dsn=self.dsn,
            min_size=self.min_size,
            max_size=self.max_size,
            max_inactive_connection_lifetime=self.max_inactive_connection_lifetime,
            command_timeout=self.command_timeout,
        )

    async def stop(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    @asynccontextmanager
    async def acquire(self) -> AsyncIterator[Any]:
        """Acquire a connection from the pool."""
        if self._pool is None:
            raise RuntimeError("PostgresPool not started; call start() first")
        async with self._pool.acquire() as conn:
            yield conn

    async def execute(self, sql: str, *args: Any) -> str:
        """Execute a single SQL statement (returns status string)."""
        async with self.acquire() as conn:
            return await conn.execute(sql, *args)

    async def executemany(self, sql: str, args: list[tuple]) -> None:
        """Execute a SQL statement with many argument sets."""
        async with self.acquire() as conn:
            await conn.executemany(sql, args)

    async def copy_records_to_table(
        self, table_name: str, columns: list[str], records: list[tuple]
    ) -> None:
        """Bulk-insert records via COPY FROM STDIN (50-100x faster than INSERT).

        This is the primary write path for high-volume metrics and flows.
        """
        async with self.acquire() as conn:
            await conn.copy_records_to_table(
                table_name=table_name, columns=columns, records=records
            )

    async def fetch(self, sql: str, *args: Any) -> list[Any]:
        async with self.acquire() as conn:
            return await conn.fetch(sql, *args)

    async def fetchrow(self, sql: str, *args: Any) -> Any:
        async with self.acquire() as conn:
            return await conn.fetchrow(sql, *args)

    async def fetchval(self, sql: str, *args: Any) -> Any:
        async with self.acquire() as conn:
            return await conn.fetchval(sql, *args)


@dataclass
class HTTPClientPool:
    """Async wrapper around aiohttp.ClientSession.

    Usage:
        pool = HTTPClientPool()
        await pool.start()
        resp = await pool.get("https://api.example.com/data")
        await pool.stop()
    """
    pool_size: int = 100
    timeout: float = 30.0
    _session: Any = field(default=None, repr=False)
    _connector: Any = field(default=None, repr=False)

    async def start(self) -> None:
        import aiohttp
        self._connector = aiohttp.TCPConnector(limit=self.pool_size)
        self._session = aiohttp.ClientSession(
            connector=self._connector,
            timeout=aiohttp.ClientTimeout(total=self.timeout),
        )

    async def stop(self) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None

    async def get(self, url: str, **kwargs: Any) -> Any:
        if self._session is None:
            raise RuntimeError("HTTPClientPool not started")
        async with self._session.get(url, **kwargs) as resp:
            return resp

    async def post(self, url: str, **kwargs: Any) -> Any:
        if self._session is None:
            raise RuntimeError("HTTPClientPool not started")
        async with self._session.post(url, **kwargs) as resp:
            return resp
