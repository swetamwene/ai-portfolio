"""Apply pending SQL files from migrations/. Lists them only, unless given --apply.

uv run --env-file ../../../.env python scripts/migrate.py [--apply]
"""

import os
import sys
from pathlib import Path

import psycopg

MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"


def applied_versions(db: psycopg.Connection) -> set[str]:
    if db.execute("select to_regclass('agentdesk.schema_migrations')").fetchone()[0] is None:
        return set()
    return {row[0] for row in db.execute("select version from agentdesk.schema_migrations")}


def migrate(url: str, apply: bool) -> list[str]:
    """Return the pending versions, applying each in its own transaction if asked."""
    with psycopg.connect(url, prepare_threshold=None, autocommit=True) as db:
        done = applied_versions(db)
        pending = [path for path in sorted(MIGRATIONS.glob("*.sql")) if path.stem not in done]
        if apply:
            for path in pending:
                with db.transaction():
                    db.execute(path.read_text(encoding="utf-8"))
                    db.execute(
                        "insert into agentdesk.schema_migrations (version) values (%s)",
                        (path.stem,),
                    )
        return [path.stem for path in pending]


if __name__ == "__main__":
    apply = "--apply" in sys.argv[1:]
    names = migrate(os.environ["DATABASE_URL"], apply)
    print("Applied:" if apply else "Pending (nothing changed):", ", ".join(names) or "none")
