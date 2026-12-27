"""MCP profile (mcp 2.4.1): the envelope travels in ``_meta`` of ``tools/call``."""

from __future__ import annotations

from typing import Any

from mcp.server import MethodMiddleware
from mcp_types import CallToolResult, TextContent

from handfast.profiles.envelope import MCP_EXTENSION, MCP_KEY
from handfast.verifier import Verifier


def client_meta(token: str) -> dict[str, str]:
    """What the client puts in ``_meta`` of the request."""
    return {MCP_KEY: token}


class HandfastServerMiddleware(MethodMiddleware):  # type: ignore[misc]
    """Checks the envelope before the tool runs. A refusal is a tool result, not an exception."""

    extension = MCP_EXTENSION

    def __init__(self, verifier: Verifier) -> None:
        self.verifier = verifier
        self.outcomes: list[Any] = []

    async def on_call_tool(self, ctx: Any, params: Any, call_next: Any) -> Any:
        meta = getattr(params, "meta", None)
        extra = (getattr(meta, "model_extra", None) or {}) if meta is not None else {}
        token = extra.get(MCP_KEY) or (meta.get(MCP_KEY) if isinstance(meta, dict) else None)
        out = self.verifier.check(token, params.name, params.arguments or {})
        self.outcomes.append(out)
        if not out.ok:
            return CallToolResult(content=[TextContent(type="text", text=out.message)], isError=True)
        return await call_next(ctx, params)
