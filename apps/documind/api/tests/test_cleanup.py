import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import SecretStr
from test_documents import World

AUTH = {"Authorization": "Bearer test-cron-secret"}


@pytest.fixture
def world():
    world = World()
    world.client.app.state.settings.cron_secret = SecretStr("test-cron-secret")
    return world


def expire(world, age=timedelta(days=1)):
    world.repo.sessions = {s: datetime.now(UTC) - age for s in world.repo.sessions}


def test_deletes_files_and_rows_of_expired_sessions(world):
    world.upload(world.visitor())
    expire(world)
    keeper = world.visitor()
    world.upload(keeper, "keep.txt")
    response = world.client.get("/v1/cron/daily", headers=AUTH)
    assert response.json() == {"deleted_sessions": 1, "deleted_files": 1}
    assert len(world.storage.objects) == len(world.repo.docs) == 1
    assert world.client.get("/v1/documents", headers=keeper).json()[0]["name"] == "keep.txt"


def test_rows_survive_if_the_files_cannot_be_deleted(world):
    world.upload(world.visitor())
    expire(world)
    world.storage.broken = True
    assert world.client.get("/v1/cron/daily", headers=AUTH).status_code == 502
    assert len(world.repo.sessions) == len(world.repo.docs) == 1
    world.storage.broken = False  # the next run finishes the job
    assert world.client.get("/v1/cron/daily", headers=AUTH).json()["deleted_files"] == 1


def test_waits_out_the_upload_url_lifetime(world):
    world.upload(world.visitor())
    expire(world, timedelta(hours=1))
    assert world.client.get("/v1/cron/daily", headers=AUTH).json()["deleted_sessions"] == 0


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}])
def test_needs_the_secret(world, headers):
    assert world.client.get("/v1/cron/daily", headers=headers).status_code == 401


def test_is_closed_when_no_secret_is_set():
    response = World().client.get("/v1/cron/daily", headers={"Authorization": "Bearer "})
    assert response.status_code == 401


def test_vercel_runs_it_daily():
    config = json.loads((Path(__file__).parent.parent / "vercel.json").read_text())
    assert config["crons"] == [{"path": "/v1/cron/daily", "schedule": "0 3 * * *"}]
