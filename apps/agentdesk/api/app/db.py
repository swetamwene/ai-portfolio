"""One Postgres connection per request, shared by our queries and LangGraph's saver.

The Supabase transaction pooler lends a real connection only while a transaction is open, so
waiting for the model holds nothing. Prepared statements are off because that pooler does
not support them.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import psycopg
from psycopg.rows import dict_row


class Database:
    def __init__(self, url: str, connection: psycopg.AsyncConnection) -> None:
        self.url = url
        self.connection = connection
        # LangGraph saves from its own tasks, while we save events on the same connection.
        self._lock = asyncio.Lock()

    @asynccontextmanager
    async def transaction(self, binary: bool = False) -> AsyncIterator[psycopg.AsyncCursor]:
        """Commits when the block ends; an exception rolls back."""
        async with (
            self._lock,
            self.connection.transaction(),
            self.connection.cursor(binary=binary) as cursor,
        ):
            yield cursor

    async def close(self) -> None:
        """Close, never commit: finished transactions have committed, a cut-off one must not.

        The lock matters. After a cancelled request LangGraph may still be saving from a task of
        its own, and closing a connection that is in use crashes the process.
        """
        async with self._lock:
            await self.connection.close()


@asynccontextmanager
async def connect(url: str) -> AsyncIterator[Database]:
    connection = await psycopg.AsyncConnection.connect(
        url, autocommit=True, prepare_threshold=None, row_factory=dict_row, connect_timeout=10
    )
    db = Database(url, connection)
    try:
        yield db
    finally:
        await db.close()
