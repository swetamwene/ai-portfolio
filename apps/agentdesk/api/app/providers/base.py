"""The interface the rest of the app depends on, so the model vendor can be swapped.

A conversation is a list of plain dicts, because LangGraph saves it in Postgres:
  {"role": "user", "text": ...}
  {"role": "model", "raw": ...}   exactly what the vendor returned, sent back unchanged
  {"role": "tool", "id": ..., "name": ..., "result": {...}}
"""

from dataclasses import dataclass, field
from typing import Protocol

from pydantic import BaseModel


class ProviderError(Exception):
    """The model service failed or returned something unusable."""


class ProviderRateLimited(ProviderError):
    """Quota reached. The run keeps its checkpoint and can continue later."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args: type[BaseModel]  # the model sees its JSON schema; our code validates with it


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass(frozen=True)
class Usage:
    tokens_in: int = 0
    tokens_out: int = 0


@dataclass(frozen=True)
class Reply:
    raw: dict
    calls: list[ToolCall] = field(default_factory=list)
    usage: Usage = Usage()
    latency_ms: int = 0  # of the request that succeeded, without waits and retries


class ChatModel(Protocol):
    async def complete(
        self, system: str, messages: list[dict], tools: list[Tool], must_call: bool
    ) -> Reply:
        """One model turn. With must_call the model has to call one of the tools."""
        ...
