"""LangGraph's own Postgres saver, kept inside the agentdesk schema.

The package writes table names without a schema, so its tables would land in "public".
`set local` lasts for one transaction only. That matters on a transaction pooler, where the
next transaction on the same real connection can belong to another app.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg import AsyncCursor

from app.db import Database


class Checkpointer(AsyncPostgresSaver):
    def __init__(self, db: Database) -> None:
        super().__init__(conn=db.connection)
        self._db = db

    @asynccontextmanager
    async def _cursor(self, *, pipeline: bool = False) -> AsyncIterator[AsyncCursor]:
        # Every query of the saver goes through this method. It is private, which is why
        # requirements.txt pins the exact version and the tests use the real tables.
        async with self._db.transaction(binary=True) as cursor:
            await cursor.execute("set local search_path to agentdesk")
            yield cursor
