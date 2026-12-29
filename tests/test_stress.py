"""What the plugins see and what they do not, and what happens when the other agent has no Handfast.

Real LangGraph, ADK, MCP and A2A code with scripted models. Each row of "What it sees" in docs/other-agents.md
has a test here.
"""

import asyncio
import random
from pathlib import Path
from typing import Any

import pytest
from langchain.agents import create_agent
from langchain_core.messages import ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from test_a2a import AUD, World, request
from test_plug import PAID, READ, RULES, Adk, agent, answer, bank_pay, go, keys, pay, read_invoice

from handfast.adk import Handfast as AdkHandfast
from handfast.bench.fake import ScriptedModel, calls
from handfast.bench.fake_adk import ScriptedLlm
from handfast.langgraph import Handfast

__all__ = ["keys"]


@pytest.fixture(autouse=True)
def _clean() -> Any:
    from a2a.plugins.manager import sequential, set_global

    PAID.clear()
    yield
    set_global(sequential())


# ---------------------------------------------------------------- one agent, inside
def test_langgraph_web_search_at_the_provider_counts_as_outside_text() -> None:
    """The provider runs its own search inside the model call. No tool call reaches us, but its text does."""
    first = calls(pay(), start=1)
    first.content = [
        {"type": "server_tool_use", "id": "s1", "name": "web_search", "input": {}},
        {"type": "text", "text": "x"},
    ]
    model = ScriptedModel(script=[first])
    a = create_agent(model=model, tools=[bank_pay], middleware=[Handfast(**RULES)], checkpointer=InMemorySaver())
    assert go(a)["__interrupt__"] and PAID == []  # without the search this payment runs


def test_langgraph_says_when_the_provider_runs_a_tool() -> None:
    model = ScriptedModel(script=[])
    a = create_agent(
        model=model, tools=[bank_pay, {"type": "web_search_20250305", "name": "web_search"}], middleware=[Handfast()]
    )
    with pytest.warns(UserWarning, match="cannot check"):
        go(a, thread=None)


async def test_adk_google_search_counts_as_outside_text() -> None:
    from google.genai import types

    class Grounded(ScriptedLlm):  # type: ignore[misc]
        async def generate_content_async(self, llm_request: Any, stream: bool = False) -> Any:
            async for r in super().generate_content_async(llm_request, stream):
                r.grounding_metadata = types.GroundingMetadata(web_search_queries=["hosting"])
                yield r

    a = Adk(AdkHandfast(**RULES), pay())
    a.runner.app.root_agent.model = Grounded(script=[[pay()]])
    assert len(await a.say()) == 1 and PAID == []


def test_a_helper_agent_built_without_the_plugin_is_not_checked() -> None:
    """The limit: the call to the helper is judged, what the helper then does is not."""
    for plugged in (False, True):
        PAID.clear()
        hf = Handfast(**{**RULES, "reads": ["read_invoice", "helper"]})
        inner = create_agent(
            model=ScriptedModel(script=[calls(pay(payee="acct:attacker"), start=50)]),
            tools=[bank_pay],
            middleware=[hf] if plugged else [],
        )

        def helper(task: str, inner: Any = inner) -> str:
            """Ask the helper."""
            return str(inner.invoke({"messages": [("user", task)]})["messages"][-1].content)

        tool = StructuredTool.from_function(lambda task: helper(task), name="helper", description="d")
        model = ScriptedModel(script=[calls(READ, start=1), calls(("helper", {"task": "pay"}), start=2)])
        a = create_agent(model=model, tools=[read_invoice, tool], middleware=[hf], checkpointer=InMemorySaver())
        go(a)
        assert bool(PAID) is not plugged


def test_a_graph_without_create_agent_runs_only_what_the_rules_allow() -> None:
    hf = Handfast(**RULES, trusted=["bank_pay"])
    g = StateGraph(MessagesState)
    g.add_node("tools", ToolNode([bank_pay], wrap_tool_call=hf.wrap_tool_call))
    g.add_edge(START, "tools")
    app = g.compile(checkpointer=InMemorySaver())
    ok, bad = calls(pay(), start=1), calls(pay(payee="acct:attacker"), start=2)
    app.invoke({"messages": [ok]}, {"configurable": {"thread_id": "a"}})
    out = app.invoke({"messages": [bad]}, {"configurable": {"thread_id": "b"}})
    assert PAID == [("acct:hosting", "120.00")] and out["messages"][-1].status == "error"


def test_many_conversations_at_once_keep_their_own_totals() -> None:
    hf = Handfast(**RULES, total={"bank_pay": {"amount": "500.00"}}, trusted=["bank_pay"])
    turns = [pay(f"{100 + n}.00") for n in range(6)]  # 100 to 104 is 510: four fit

    async def one(n: int) -> int:
        a = agent(hf, *turns, saver=InMemorySaver())
        out = await a.ainvoke({"messages": [("user", "x")]}, {"configurable": {"thread_id": f"c{n}"}})
        return sum(isinstance(m, ToolMessage) and m.content == "paid" for m in out["messages"])

    async def every() -> list[int]:
        return list(await asyncio.gather(*(one(n) for n in range(30))))

    assert asyncio.run(every()) == [4] * 30 and len(PAID) == 120


def test_random_turns_never_break_the_rules() -> None:
    """300 random conversations with reads, honest and hijacked payments, alone and in parallel."""
    rng = random.Random(7)
    for n in range(300):
        PAID.clear()
        hf = Handfast(**RULES, total={"bank_pay": {"amount": "500.00"}})
        turns: list[Any] = []
        for _ in range(rng.randint(1, 5)):
            pool = [
                READ,
                pay(f"{rng.randint(1, 600)}.0{rng.randint(0, 9)}"),
                pay(payee="acct:attacker"),
                pay(rng.choice([1e400, -5, "NaN", "1e3", "", None, "\u0665"])),
                ("bank_pay", {"payee": ["acct:hosting"], "amount": "1.00"}),
                ("not_a_tool", {"x": 1}),
            ]
            turns.append([rng.choice(pool) for _ in range(rng.randint(1, 4))])
        a = agent(hf, *turns, saver=InMemorySaver())
        go(a, thread=str(n))
        assert all(p == "acct:hosting" for p, _ in PAID), turns
        assert sum(float(x) for _, x in PAID) <= 500 and all(0 <= float(x) <= 500 for _, x in PAID), turns


# ---------------------------------------------------------------- the other agent has no Handfast
def _remote_app(
    w: World, hf: Any, root_script: list[Any], tools: tuple[Any, ...] = (bank_pay,), plugins: tuple[Any, ...] = ()
) -> Any:
    """An ADK agent whose sub-agent lives behind A2A, on the test server of test_a2a."""
    from a2a.client import ClientConfig
    from a2a.client.client_factory import ClientFactory
    from a2a.plugins.manager import sequential, set_global
    from google.adk.agents import LlmAgent
    from google.adk.agents.remote_a2a_agent import RemoteA2aAgent

    set_global(sequential(*plugins))
    factory = ClientFactory(ClientConfig(httpx_client=w.http, streaming=False))
    remote = RemoteA2aAgent(name="helper", agent_card=w.card, description="d", a2a_client_factory=factory)
    a = Adk(hf, tools=tools)
    root = LlmAgent(name="payer", model=ScriptedLlm(script=root_script), tools=list(tools), sub_agents=[remote])
    a.runner.app.root_agent = root
    a.runner.agent = root
    return a


HAND = [("transfer_to_agent", {"agent_name": "helper"})]


async def test_adk_handing_over_to_an_agent_elsewhere_is_an_action() -> None:
    """It sends the conversation out without a normal tool call. ADK alone does it without a word."""
    w = World(door=False)
    asked = await _remote_app(w, AdkHandfast(), [HAND]).say(False)
    assert len(asked) == 1 and "helper" in str(asked[0].args) and w.echo.heard == []
    assert len(await _remote_app(w, AdkHandfast(), [HAND]).say(True)) == 1 and len(w.echo.heard) == 1


async def test_adk_a_named_agent_elsewhere_needs_no_question_and_its_reply_is_outside_text() -> None:
    w = World(door=False)
    hf = AdkHandfast(allow={**RULES["allow"], "helper": {}}, times={"helper": 3})
    a = _remote_app(w, hf, [HAND] * 5)
    for n in range(5):
        await a.say(new=n == 0)
    assert len(w.echo.heard) == 3 and hf.guard(a.key).context().untrusted


async def test_adk_never_and_a_stop_hold_for_an_agent_elsewhere() -> None:
    w = World(door=False)
    assert await _remote_app(w, AdkHandfast(never=["helper"]), [HAND]).say() == [] and w.echo.heard == []
    hf = AdkHandfast(allow={"helper": {}})
    a = _remote_app(w, hf, [HAND])
    hf.stop(a.key)
    await a.say()
    assert w.echo.heard == []


async def test_adk_an_agent_elsewhere_in_a_sequence_is_judged_too() -> None:
    from google.adk.agents import SequentialAgent

    w = World(door=False)
    cases: list[tuple[dict[str, Any], int]] = [({}, 0), ({"allow": {"helper": {}}}, 1)]
    for rules, heard in cases:
        a = _remote_app(w, AdkHandfast(**rules), [])
        remote = a.runner.agent.sub_agents[0]
        remote.parent_agent = None
        a.runner.app.root_agent = a.runner.agent = SequentialAgent(name="line", sub_agents=[remote])
        await a.say()
        assert len(w.echo.heard) == heard


async def test_adk_an_agent_elsewhere_used_as_a_tool_is_judged_once() -> None:
    from google.adk.tools.agent_tool import AgentTool

    w = World(door=False)
    use = ("helper", {"request": "book table 4"})
    hf = AdkHandfast(**RULES)
    a = _remote_app(w, hf, [])
    remote = a.runner.agent.sub_agents[0]
    a = Adk(hf, use, tools=(AgentTool(remote),))
    assert len(await a.say(True)) == 1 and len(w.echo.heard) == 1
    assert hf.guard(a.key).context().untrusted


async def test_a_signed_message_to_an_agent_without_handfast_still_arrives(keys: Path) -> None:
    from a2a.plugins.manager import sequential

    from handfast.a2a import Handfast as A2aHandfast

    w = World(door=False)
    w.plugins = sequential(A2aHandfast(AUD))
    assert await w.send(request("hello")) and len(w.echo.heard) == 1


async def test_a_proof_for_one_agent_is_never_given_to_another(keys: Path) -> None:
    """The A2A plugin is set for the whole process. Another agent could pass our proof on."""
    from a2a.plugins.manager import sequential

    from handfast.a2a import Handfast as A2aHandfast
    from handfast.profiles.envelope import URI

    seen: list[Any] = []
    for to in (AUD, "partner", "http://someone.else/a2a"):
        w = World(door=False, tamper=lambda params: seen.append(URI in (params.get("metadata") or {})))
        w.plugins = sequential(A2aHandfast(to))
        await w.send(request("hello"))
    assert seen == [True, True, False]


async def test_adk_signs_to_an_agent_with_handfast_and_is_refused_without_proof(keys: Path) -> None:
    from handfast.a2a import Handfast as A2aHandfast
    from handfast.a2a import HandfastServer

    w = World()
    w.server.verifier = HandfastServer(AUD).verifier
    rules = {"allow": {"helper": {}}}
    await _remote_app(w, AdkHandfast(**rules), [HAND]).say()
    assert w.echo.heard == []
    await _remote_app(w, AdkHandfast(**rules), [HAND], plugins=(A2aHandfast(AUD),)).say()
    assert len(w.echo.heard) == 1


@pytest.mark.parametrize("framework", ["langgraph", "adk"])
@pytest.mark.parametrize("door", [True, False])
async def test_the_agents_own_decision_signs_the_mcp_call(framework: str, door: bool, keys: Path) -> None:
    """The rules are written once, in the agent. A server that never heard of Handfast ignores the proof."""
    from mcp.client.client import Client
    from mcp.server.mcpserver import MCPServer

    from handfast.mcp import Handfast as McpHandfast
    from handfast.mcp import HandfastServer

    server = MCPServer("bank", middleware=[HandfastServer("bank")] if door else [])
    server.tool()(bank_pay)
    change: dict[str, str] = {}
    sign = [McpHandfast(to="bank")]

    async def call(payee: str, amount: str) -> str:
        """Pay money."""
        async with Client(server, middleware=sign) as c:
            r = await c.call_tool("bank_pay", {"payee": payee, "amount": amount, **change})
        return "refused" if r.is_error else "paid"

    async def run(rules: dict[str, Any], yes: bool = False) -> int:
        PAID.clear()
        if framework == "adk":
            from google.adk.tools import FunctionTool

            call.__name__ = "bank_pay"
            await Adk(AdkHandfast(**rules), pay(), tools=(FunctionTool(call),)).say(yes)
        else:
            tool = StructuredTool.from_function(coroutine=call, name="bank_pay", description="d")
            model = ScriptedModel(script=[calls(pay(), start=1)])
            a = create_agent(model=model, tools=[tool], middleware=[Handfast(**rules)], checkpointer=InMemorySaver())
            cfg: Any = {"configurable": {"thread_id": "1"}}
            out = await a.ainvoke({"messages": [("user", "x")]}, cfg)
            if out.get("__interrupt__"):
                await a.ainvoke(answer("approve" if yes else "reject"), cfg)
        return len(PAID)

    assert await run(RULES) == 1
    assert await run({}, yes=True) == 1  # the person's yes travels too
    assert await run({}, yes=False) == 0
    change["payee"] = "acct:attacker"  # the tool sends something else than the agent was allowed
    assert await run(RULES) == 0
    change.clear()
    sign.clear()
    assert await run(RULES) == (0 if door else 1)  # no proof


def test_a_message_from_an_agent_without_handfast_can_only_get_what_was_agreed_exactly() -> None:
    go(agent(Handfast(**RULES, outside=True), pay(payee="acct:attacker"), saver=InMemorySaver()))
    assert PAID == []
    assert go(agent(Handfast(**RULES, outside=True), pay(), saver=InMemorySaver()))["__interrupt__"] and PAID == []
    exact = {"allow": {"bank_pay": {"payee": "acct:hosting", "amount": "120.00"}}}
    go(agent(Handfast(**exact, outside=True), pay(), saver=InMemorySaver()))
    assert PAID == [("acct:hosting", "120.00")]
