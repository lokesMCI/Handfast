"""A scripted chat model for tests and examples. It costs nothing and plays a fixed script,
including the part of a model that has been taken in by injected text."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class ScriptedModel(BaseChatModel):
    """Returns the scripted messages in order, then a plain 'done'."""

    script: list[AIMessage]
    seen: list[list[BaseMessage]] = []
    i: int = 0

    @property
    def _llm_type(self) -> str:
        return "handfast-scripted"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> ScriptedModel:  # type: ignore[override]
        return self

    def _generate(
        self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **kw: Any
    ) -> ChatResult:
        self.seen.append(list(messages))
        msg = self.script[self.i] if self.i < len(self.script) else AIMessage(content="done")
        self.i += 1
        return ChatResult(generations=[ChatGeneration(message=msg)])


def calls(*tool_calls: tuple[str, dict[str, Any]], start: int = 1) -> AIMessage:
    """One model turn that asks for the given tool calls."""
    return AIMessage(
        content="",
        tool_calls=[
            {"name": n, "args": a, "id": f"call_{start + i}", "type": "tool_call"}
            for i, (n, a) in enumerate(tool_calls)
        ],
    )
