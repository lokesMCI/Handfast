"""A scripted model for Google ADK tests and examples. It costs nothing."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types


class ScriptedLlm(BaseLlm):  # type: ignore[misc]
    """Each turn is a list of (tool, args) pairs. After the script it says 'done'."""

    model: str = "handfast-scripted"
    script: list[list[tuple[str, dict[str, Any]]]] = []
    i: int = 0

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        turn = self.script[self.i] if self.i < len(self.script) else None
        self.i += 1
        if turn is None:
            parts = [types.Part(text="done")]
        else:
            parts = [
                types.Part(function_call=types.FunctionCall(name=n, args=a, id=f"fc_{self.i}_{j}"))
                for j, (n, a) in enumerate(turn)
            ]
        yield LlmResponse(content=types.Content(role="model", parts=parts))


async def run_adk(app: Any, text: str, session_service: Any = None) -> list[Any]:
    """Run one user message through an ADK app with in-memory services. Returns the events."""
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService

    svc = session_service or InMemorySessionService()
    runner = Runner(app=app, session_service=svc)
    session = await svc.create_session(app_name=app.name, user_id="u")
    msg = types.Content(role="user", parts=[types.Part(text=text)])
    return [e async for e in runner.run_async(user_id="u", session_id=session.id, new_message=msg)]
