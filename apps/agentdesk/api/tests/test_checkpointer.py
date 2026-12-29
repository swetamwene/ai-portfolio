"""The checkpoint tables are written by hand in our migration. They must match the package."""

import asyncio

import psycopg
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row

TABLES = ("checkpoints", "checkpoint_blobs", "checkpoint_writes")


def columns(sql, schema):
    return sql(
        """select table_name, column_name, data_type, is_nullable, column_default
           from information_schema.columns
           where table_schema = %s and table_name = any(%s) order by 1, 2""",
        schema,
        list(TABLES),
    )


def test_our_tables_match_what_the_package_would_create(sql, shop_database):
    sql("drop schema if exists saver_check cascade")
    sql("create schema saver_check")

    async def create():
        url = psycopg.conninfo.make_conninfo(shop_database, options="-c search_path=saver_check")
        async with await psycopg.AsyncConnection.connect(
            url, autocommit=True, row_factory=dict_row
        ) as connection:
            await AsyncPostgresSaver(connection).setup()

    try:
        asyncio.run(create())
        assert len(columns(sql, "agentdesk")) == 22
        assert columns(sql, "agentdesk") == columns(sql, "saver_check")
    finally:
        sql("drop schema saver_check cascade")


def test_nothing_is_ever_created_in_public(sql):
    assert sql("select tablename from pg_tables where schemaname = 'public'") == []


def test_every_table_has_row_level_security(sql):
    open_tables = sql(
        "select tablename from pg_tables where schemaname = 'agentdesk' and not rowsecurity"
    )
    assert open_tables == []

