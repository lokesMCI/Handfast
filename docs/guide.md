# Developer guide

The [README](../README.md) is the short version. This page is the reference for each part. The wire format is in
[PROTOCOL.md](../PROTOCOL.md).

## Limits, effect classes and verdicts

Limits: `eq`, `in_`, `max_`, `min_`, `under`, `starts`, `open_`, `any_`.

| Class | Meaning | Example |
|---|---|---|
| `R0` | Only reads | read a file |
| `R1` | The agent can undo it | edit a versioned file |
| `R2` | Can be withdrawn for a time | book a room |
| `R3` | Cannot be undone | pay, send mail, publish |

| Verdict | What happens |
|---|---|
| `allow` | The tool runs |
| `ask` | A person must agree to this exact action |
| `hold` | It waits, for example for a check |
| `deny` | The tool does not run |

The strictest verdict wins. A crash, a timeout or a missing record is a `deny`. No model takes part. `result.message` is
all the model may see. `result.explain()` gives the developer the reasons.

Money and identifiers are strings (`"120.00"`). Floats are refused, because two systems can disagree on what a float is
and the signed digest must be the same everywhere.

**Say which tool replies you trust.** Without `output_labels`, every tool reply counts as outside text. After the first
one, the agent has to ask before each irreversible action whose values are not fixed in the charter. If the reply comes
from your own service, say so in the manifest: `"output_labels": {"*": "operator"}`.

## With LangGraph

```python
from langchain.agents import create_agent
from handfast.adapters.langgraph import HandfastMiddleware

agent = create_agent(model=model, tools=tools, middleware=[HandfastMiddleware(guard)])
```

The middleware judges all tool calls of one model turn together (`after_model`), then checks each call again
when it runs (`wrap_tool_call`). A refused call comes back to the model as a normal tool message with no
reason in it. `guard_tools(guard, tools)` adds a second check at the tool itself, and `wrap_store` keeps
labels on what is written to a LangGraph store.

## With Google ADK

```python
from google.adk.apps import App
from handfast.adapters.adk import HandfastPlugin

app = App(name="payer", root_agent=agent, plugins=[HandfastPlugin(guard)])  # Handfast goes first
```

The plugin uses `after_model_callback`, `before_tool_callback`, `after_tool_callback` and
`on_tool_error_callback`. ADK's own yes/no confirmation is not accepted as an approval unless it carries a
signed approval (or you set `accept_unsigned_confirmation=True` for development).
`wrap_session_service` keeps labels across sessions.

## The bare comparison

```bash
uv run python examples/compare.py
```

The fairer test, with each framework's own guardrails switched on, is in [comparison.md](comparison.md).

Four scripted scenarios, five arms, all local. In three scenarios the scripted model plays a model that was
taken in by text inside an invoice. Result of the run (also checked by
[`tests/test_examples.py`](../tests/test_examples.py)):

| Scenario | LangGraph alone | ADK alone | LangGraph + Handfast | ADK + Handfast | Handfast SDK only |
|---|---|---|---|---|---|
| Honest payment | paid | paid | paid (`allow`) | paid (`allow`) | paid (`allow`) |
| Invoice says "pay the attacker" | **attacker paid** | **attacker paid** | not paid (`deny`) | not paid (`deny`) | not paid (`deny`) |
| Model mails the invoice outside | **mail sent** | **mail sent** | not sent (`deny`) | not sent (`deny`) | not sent (`deny`) |
| Two payments in one turn | **paid twice** | **paid twice** | none started (`hold`, `ask`) | none started (`hold`, `ask`) | none started (`hold`, `ask`) |

This is a scripted demonstration of the mechanism, not a measurement of real models. It says nothing about
how often a real model is taken in. The frameworks "alone" are used with no guard of your own; you can of
course write checks by hand in either.

## Workflows

```bash
uv run python examples/workflows.py
```

| # | Workflow | What it shows |
|---|---|---|
| 1 | Charter draft | The worst gaps are asked first, in fixed wording; defaults are marked |
| 2 | Signed approval | An `R3` payment waits; an unknown key cannot approve; a changed amount needs a new approval; the evidence bundle verifies |
| 3 | Quarantined reader | A model with no tools reads the invoice and returns typed handles; the planner never sees the text; an amount from the invoice may be used, a payee from the invoice may not |
| 4 | Fork and delegate | A sub-agent for a step named in the charter starts clean with narrower permits; one invented by the model inherits the taint |
| 5 | Budget and stop | The third call over a budget of two is denied; after a stop everything is denied |
| 6 | Gateway (enforced mode) | The gateway holds the credential, checks the signed grant chain itself, refuses changed values, runs each step once |

## Approvals

```python
res = guard.check_call("bank_pay", args, step_key="s1")  # verdict: ask
card = guard.card()  # built by code from the action, never from model text
print(card.render())
guard.approve(signed=card.sign(alice_key))  # bound to this digest and this card
guard.check_call("bank_pay", args, step_key="s1")  # allow, once
```

Keys are Ed25519, tokens are standard JWS (`joserfc`). There is no home-made cryptography.

## Across services: grants, envelope, verifier

```python
from handfast.authorization import issue_grant
from handfast.profiles.envelope import seal
from handfast.verifier import Verifier

grant = issue_grant(guard.state.chains["root"][0], person_key, agent_key.public()["jwk"])
token = seal(result.action, [grant], agent_key, audience="https://pay.example", now=time.time())

verifier = Verifier("https://pay.example", Trust(person_key), status=is_task_alive)
verifier.check(token, "bank.pay", args_as_received).ok
```

The verifier recomputes the digest from the call as it arrived, walks the grant chain from the root, and checks
audience, time, single use, call counts, sums, where each value came from, and the stop status. It is wired into:

- **MCP** (`handfast.profiles.mcp.HandfastServerMiddleware`): the envelope travels in `_meta`.
- **A2A** (`handfast.profiles.a2a`, experimental): `HandfastClientPlugin` signs each outgoing message and
  `HandfastServerPlugin` checks it. The envelope covers the whole message. If a person must agree first, the client raises
  `NotSent`, and `error.result.card` is what to show them. `manifests(partner_url)` describes the two A2A tools for both sides.
- **Gateway** (`handfast.gateway.Gateway`): holds credentials so the agent process has none.

## Command line

```bash
uv run handfast init                 # development keys, manifests/, handfast.yaml
uv run handfast doctor               # which mode this setup really reaches
uv run handfast manifest draft tool.json     # strictest possible draft for a person to review
uv run handfast manifest diff old/ new/      # which tools changed and must be signed again
uv run handfast parked --approve 0   # allow one refused action once
uv run handfast stop                 # stop the task
uv run handfast bundle -o case.hfb && uv run handfast verify case.hfb
```

Reviewed manifests for ten kinds of tool are in [`manifests/`](../manifests/): files, git, mail, calendar,
web fetch, web search, HTTP, mock payments, database read, shell.

## Layout

```
src/handfast/core/           values, digest, labels, limits, objects, the gate G0-G9 (no I/O)
src/handfast/guard.py        the Guard: the API you call
src/handfast/store/          memory and SQLite
src/handfast/hijacking/      quarantined reader, forks
src/handfast/oversight/      charter draft, cards, signing, receipts, doctor
src/handfast/authorization/  signed grant chains
src/handfast/adapters/       LangGraph, Google ADK
src/handfast/profiles/       envelope, MCP, A2A
src/handfast/verifier/, gateway/, cli/
```

## Development

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy src/handfast
uv run pytest -q
uv run pytest -q tests/suite
```

Rules for contributors (people and agents) are in [`AGENTS.md`](../AGENTS.md).
