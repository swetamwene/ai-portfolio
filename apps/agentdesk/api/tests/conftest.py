"""The tests run the real SQL and the real LangGraph saver on a throwaway Postgres.

CI provides one. Without TEST_DATABASE_URL the tests that need it are skipped. They drop the
agentdesk schema, so any host that is not local is refused.
"""

import os

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from scripts.migrate import migrate
from scripts.seed import seed
from tests.fakes import FakeCounter, ScriptedModel

URL = os.environ.get("TEST_DATABASE_URL", "")


@pytest.fixture(scope="session")
def shop_database():
    if not URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    host = psycopg.conninfo.conninfo_to_dict(URL).get("host", "")
    assert host in ("localhost", "127.0.0.1"), "tests drop the schema: local databases only"
    with psycopg.connect(URL, autocommit=True) as db:
        db.execute("drop schema if exists agentdesk cascade")
    assert migrate(URL, apply=True) == ["001_init"]
    assert migrate(URL, apply=True) == []  # running twice is safe
    seed(URL)
    seed(URL)
    return URL


@pytest.fixture
def sql(shop_database):
    """Run a statement directly, starting each test without visitors."""

    def execute(statement, *values):
        with psycopg.connect(shop_database, autocommit=True) as db:
            cursor = db.execute(statement, values)
            return cursor.fetchall() if cursor.description else None

    execute("delete from agentdesk.sessions")
    return execute


@pytest.fixture
def model():
    return ScriptedModel()


@pytest.fixture
def counter():
    return FakeCounter()


@pytest.fixture
def new_client(sql, shop_database, model, counter):
    """Build an app from nothing, as a cold start does. Only Postgres is shared."""

    def build():
        settings = Settings(database_url=shop_database, cron_secret="s3cret")
        return TestClient(create_app(settings, model, counter))

    return build


@pytest.fixture
def client(new_client):
    return new_client()
