"""Per-IP and global daily limits, counted in Upstash Redis over REST.

Fixed windows: simple to explain, at the cost of allowing up to twice the limit across a
window boundary. If Redis cannot be reached the request is refused, because an unlimited
public endpoint could use up the whole model quota.
"""

import hashlib
import time
from typing import Protocol

import httpx
from fastapi import Depends, Request

from app.errors import ApiError
from app.limits import RATES

DAY = 86_400


class Counter(Protocol):
    async def increment(self, key: str, ttl: int) -> int: ...


class CounterError(Exception):
    pass


class UpstashCounter:
    def __init__(self, client: httpx.AsyncClient, url: str, token: str) -> None:
        self._client = client
        self._url = url.rstrip("/") + "/pipeline"  # Upstash's batch endpoint
        self._headers = {"Authorization": f"Bearer {token}"}

    async def increment(self, key: str, ttl: int) -> int:
        # NX sets the expiry only when the key is new, so the window does not slide.
        commands = [["INCR", key], ["EXPIRE", key, ttl, "NX"]]
        try:
            response = await self._client.post(
                self._url, headers=self._headers, json=commands, timeout=5
            )
            response.raise_for_status()
            return int(response.json()[0]["result"])
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise CounterError(type(exc).__name__) from exc


def client_ip(request: Request) -> str:
    # Vercel overwrites x-forwarded-for, so it cannot be spoofed there. Anywhere else the
    # header is whatever the caller typed, so use the socket address.
    if request.app.state.settings.vercel:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _ip_key(action: str, kind: str, ip: str, period: int) -> str:
    ip_hash = hashlib.sha256(ip.encode()).hexdigest()[:16]  # no raw IPs in Redis
    return f"agentdesk:limit:{action}:{kind}:{ip_hash}:{period}"


def _day_key(action: str, now: float) -> str:
    return f"agentdesk:limit:{action}:day:{int(now // DAY)}"


async def _add(counter: Counter, key: str, ttl: int) -> int:
    try:
        return await counter.increment(key, ttl)
    except CounterError as exc:
        raise ApiError(503, "limits_unavailable", "The service is busy. Try again.") from exc


async def check_ip(counter: Counter, action: str, ip: str, now: float) -> None:
    """This visitor's burst and daily limits. Runs before anything else."""
    rate = RATES[action]
    key = _ip_key(action, "ip", ip, int(now // rate.ip_window))
    if await _add(counter, key, rate.ip_window) > rate.per_ip:
        wait = rate.ip_window - int(now % rate.ip_window)
        raise _limited("Too many requests. Slow down a little.", wait)
    # After the burst check, so refused bursts do not use up the visitor's day.
    if await _add(counter, _ip_key(action, "ipday", ip, int(now // DAY)), DAY) > rate.per_ip_day:
        raise _limited("You have reached today's limit for this demo.", DAY - int(now % DAY))


async def count_shared(counter: Counter, action: str, now: float) -> None:
    """Take from the quota all visitors share. Call only for a request that will be served."""
    cap = RATES[action].per_day
    if cap is not None and await _add(counter, _day_key(action, now), DAY) > cap:
        raise _limited("The demo's daily limit is reached.", DAY - int(now % DAY))


def _limited(message: str, retry_after: int) -> ApiError:
    return ApiError(429, "rate_limited", message, {"Retry-After": str(retry_after)})


def limited(action: str):
    async def dependency(request: Request) -> None:
        await check_ip(request.app.state.counter, action, client_ip(request), time.time())

    return Depends(dependency)
