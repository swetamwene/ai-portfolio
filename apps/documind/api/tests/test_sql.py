"""Checks on the SQL that need no database. pglast is Postgres's own parser."""

import re

import pglast
import pytest

from app import postgres
from scripts.migrate import MIGRATIONS

# Pieces that are only ever used inside a statement.
FRAGMENTS = {"LIVE_SESSION", "SIMILARITY", "HIT_COLUMNS", "SEARCHABLE"}

STATEMENTS = {
    name: value
    for name, value in vars(postgres).items()
    if name.isupper() and isinstance(value, str) and name not in FRAGMENTS
}


def test_migration_files_parse():
    for path in MIGRATIONS.glob("*.sql"):
        assert pglast.parse_sql(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", STATEMENTS)
def test_statement_parses(name):
    assert pglast.parse_sql(re.sub(r"%\(\w+\)s", "$1", STATEMENTS[name]))


# The cleanup job is meant to act on expired sessions, and only on those.
CLEANUP = {"SELECT_EXPIRED", "SELECT_EXPIRED_PATHS", "DELETE_EXPIRED"}


@pytest.mark.parametrize("name", sorted(CLEANUP))
def test_cleanup_only_touches_expired_sessions(name):
    assert "expires_at < now()" in STATEMENTS[name]


@pytest.mark.parametrize("name", sorted(set(STATEMENTS) - CLEANUP - {"CREATE_SESSION"}))
def test_every_statement_rejects_expired_sessions(name):
    assert "expires_at > now()" in STATEMENTS[name]


def test_every_table_has_row_level_security():
    sql = (MIGRATIONS / "001_init.sql").read_text(encoding="utf-8")
    tables = re.findall(r"create table (documind\.\w+)", sql)
    assert len(tables) == 7
    for table in tables:
        assert f"alter table {table} enable row level security;" in sql
