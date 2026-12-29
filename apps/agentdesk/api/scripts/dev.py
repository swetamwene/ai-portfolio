"""Run the API locally. Use this on Windows: plain `uvicorn app.main:app` picks a loop
psycopg cannot use.

uv run --env-file ../../../.env python scripts/dev.py
"""

import sys
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.loop import uvicorn_loop  # noqa: E402

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, loop=uvicorn_loop())
