"""Guards for how the code behaves where it is deployed or run."""

import ast
import asyncio
import json
from pathlib import Path

import pytest
from uvicorn.importer import import_from_string

from app import limits, loop

ROOT = Path(__file__).resolve().parent.parent


def pipelined_calls(source: str) -> set[str]:
    """Method names used in the code (not comments) that put psycopg in pipeline mode."""
    names = {node.attr for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Attribute)}
    return names & {"executemany", "pipeline"}


def test_app_never_uses_executemany_or_pipeline_mode():
    for path in (ROOT / "app").rglob("*.py"):
        assert not pipelined_calls(path.read_text(encoding="utf-8")), path


@pytest.mark.parametrize("call", ["cursor.executemany(q, rows)", "connection.pipeline()"])
def test_the_guard_catches_them(call):
    assert pipelined_calls(call)


def test_windows_gets_a_selector_loop(monkeypatch):
    monkeypatch.setattr(loop.sys, "platform", "win32")
    assert loop.loop_factory() is asyncio.SelectorEventLoop
    assert import_from_string(loop.uvicorn_loop()) is asyncio.SelectorEventLoop


def test_linux_keeps_its_defaults(monkeypatch):
    monkeypatch.setattr(loop.sys, "platform", "linux")
    assert loop.loop_factory() is None
    assert loop.uvicorn_loop() == "auto"


def test_lease_outlives_the_function_time_limit():
    config = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    assert config["functions"]["app/main.py"]["maxDuration"] == 60
    assert limits.LEASE_SECONDS > 60
