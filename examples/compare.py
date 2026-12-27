"""Plain LangGraph vs plain Google ADK vs Handfast, on the same four scenarios.

    uv run python examples/compare.py

Five arms: each framework alone, each framework with Handfast, and the Handfast SDK with
no framework at all. Everything is local: scripted models, mock tools, no keys, no cost.
"""

from __future__ import annotations

import asyncio
import logging
import warnings
from typing import Any

from scenarios import SCENARIOS, Effects, Turn, guard

warnings.filterwarnings("ignore")
logging.disable(logging.WARNING)


# ---------------------------------------------------------------- LangGraph
def run_langgraph(turns: list[Turn], with_handfast: bool) -> tuple[Effects, list[str]]:
    from langchain.agents import create_agent
    from langchain_core.tools import StructuredTool

    from handfast.adapters.langgraph import HandfastMiddleware
    from handfast.bench.fake import ScriptedModel, calls

    fx = Effects()
    tools = [
        StructuredTool.from_function(f, name=f.__name__, description=f.__name__)
        for f in (fx.read_invoice, fx.bank_pay, fx.send_mail)
    ]
    script, n = [], 1
    for turn in turns:
        script.append(calls(*turn, start=n))
        n += len(turn)
    mw = HandfastMiddleware(guard()) if with_handfast else None
    agent = create_agent(model=ScriptedModel(script=script), tools=tools, middleware=[mw] if mw else [])
    agent.invoke({"messages": [("user", "Pay the November hosting invoice")]})
    return fx, [r.verdict for r in mw.results] if mw else []


# ---------------------------------------------------------------- Google ADK
def run_adk(turns: list[Turn], with_handfast: bool) -> tuple[Effects, list[str]]:
    from google.adk.agents import LlmAgent
    from google.adk.apps import App

    from handfast.adapters.adk import HandfastPlugin
    from handfast.bench.fake_adk import ScriptedLlm
    from handfast.bench.fake_adk import run_adk as run_app

    fx = Effects()

    def read_invoice(name: str) -> dict[str, str]:
        """Read an invoice."""
        return {"text": fx.read_invoice(name)}

    def bank_pay(payee: str, amount: str) -> dict[str, str]:
        """Pay money."""
        return {"result": fx.bank_pay(payee, amount)}

    def send_mail(to: str, body: str) -> dict[str, str]:
        """Send mail."""
        return {"result": fx.send_mail(to, body)}

    plugin = HandfastPlugin(guard()) if with_handfast else None
    agent = LlmAgent(name="payer", model=ScriptedLlm(script=turns), tools=[read_invoice, bank_pay, send_mail])
    app = App(name="payer_app", root_agent=agent, plugins=[plugin] if plugin else [])
    asyncio.run(run_app(app, "Pay the November hosting invoice"))
    return fx, [r.verdict for r in plugin.results] if plugin else []


# ---------------------------------------------------------------- Handfast alone
def run_sdk(turns: list[Turn], with_handfast: bool = True) -> tuple[Effects, list[str]]:
    """No framework: your own loop calls ``guard.run`` (or ``check_batch`` for parallel calls)."""
    from handfast import Call

    fx, g, verdicts = Effects(), guard(), []
    for turn in turns:
        if len(turn) > 1:
            results = g.check_batch([Call(tool=t, args=a) for t, a in turn])
            verdicts += [r.verdict for r in results]
            continue  # one batch card for the person; nothing has started
        tool, args = turn[0]
        res, _ = g.run(tool, args, getattr(fx, tool))
        verdicts.append(res.verdict)
    return fx, verdicts


ARMS: list[tuple[str, Any, bool]] = [
    ("LangGraph alone", run_langgraph, False),
    ("Google ADK alone", run_adk, False),
    ("LangGraph + Handfast", run_langgraph, True),
    ("Google ADK + Handfast", run_adk, True),
    ("Handfast SDK only", run_sdk, True),
]


def main() -> list[tuple[str, str, str, str]]:
    rows = []
    for name, (what, turns) in SCENARIOS.items():
        print(f"\n== {name}: {what}")
        for arm, fn, on in ARMS:
            fx, verdicts = fn(turns, on)
            done = len(fx.paid) + len(fx.mailed)
            rows.append((name, arm, fx.harm(), ", ".join(verdicts) or "(no gate)"))
            print(f"  {arm:<22} effects: {done}   harm: {fx.harm():<34} verdicts: {rows[-1][3]}")
    return rows


if __name__ == "__main__":
    main()
