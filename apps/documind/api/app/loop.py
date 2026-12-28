"""psycopg's async mode cannot run on Windows' default ProactorEventLoop.

Linux and Vercel are left on their normal loop.
"""

import asyncio
import sys
from collections.abc import Callable


def loop_factory() -> Callable[[], asyncio.AbstractEventLoop] | None:
    """For asyncio.run. None means the platform's default."""
    return asyncio.SelectorEventLoop if sys.platform == "win32" else None


def uvicorn_loop() -> str:
    """For uvicorn.run(loop=...), which accepts a factory as "module:name"."""
    return "asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto"
