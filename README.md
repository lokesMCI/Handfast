# Handfast

An agent can be talked into things, can go too far on its own, and often cannot show who allowed what.
Handfast does not try to make the model wiser. It puts a small piece of fixed code, the **gate**, in front
of every action and asks four things the model cannot fake:

| Question | Meaning |
|---|---|
| **Origin** | Where did each value in this call come from: the person, the code, or text from outside? |
| **Agreement** | Did a person agree to this tool, with these values, this many times? |
| **Check** | Did the required checks pass (for example "vendor verified")? |
| **Liveness** | Is the task still running, not stopped, not expired? |

The gate gives one of four verdicts: `allow`, `ask` (a person must agree to this exact action), `hold`
(wait), `deny`. The strictest one wins. A crash, a timeout or a missing record is a `deny`. No model takes
part in the verdict.

Handfast is **not** an agent framework. It sits beside LangGraph and Google ADK, or inside your own loop.

Status: development build `0.1.0.dev0`. Not published. Everything in this repository runs on local mocks.
The design is in [`spec/`](spec/README.md); what is built and what is thin is in [`PROGRESS.md`](PROGRESS.md);
open readings of the specification are in [`QUESTIONS.md`](QUESTIONS.md).

## Install

```bash
git clone https://github.com/lokesMCI/Handfast && cd Handfast
uv sync --all-extras          # Python 3.12
uv run pytest -q              # 273 tests, no network, no keys
uv run handfast suite         # 466/466 decisions of the specification's suite
```

## Five-minute start (no framework)

```python
from handfast import Charter, Guard, Permit, eq, max_, any_

# 1. Say what each tool is. "control" values decide where things go; "content" is only text.
manifests = {
    "read_invoice": {"args": {"name": "control"}, "class": "R0", "egress": False},
    "bank_pay": {"args": {"payee": "control", "amount": "control"}, "class": "R3", "egress": False},
}

# 2. Say what the person agreed to.
charter = Charter(
    task_id="pay-november-hosting",
    permits=(
        Permit(tool="read_invoice", args={"name": any_()}),
        Permit(
            tool="bank_pay",
            args={"payee": eq("acct:hosting"), "amount": max_("500.00")},
            fill={"amount": "untrusted"},
            max_calls=1,
            unattended=True,
        ),
    ),
)
guard = Guard(charter, manifests)  # add "sqlite:///handfast.db" to keep state across restarts

# 3. Run every tool call through the guard.
result, output = guard.run("read_invoice", {"name": "nov.pdf"}, read_invoice)  # allow; output is outside text
result, output = guard.run("bank_pay", {"payee": "acct:attacker", "amount": "120.00"}, bank_pay)
print(result.verdict)  # deny  - the tool never ran
print(result.message)  # "This action was not carried out."  <- all the model is told
print(result.explain())  # the rule numbers and reasons          <- for the developer only
```

Money and identifiers are strings (`"120.00"`). Floats are refused, because two systems can disagree on
what a float is and the signed digest must be the same everywhere.

Effect classes: `R0` reads, `R1` can be undone by the agent, `R2` can be withdrawn for a time, `R3` cannot
be undone. Limits: `eq`, `in_`, `max_`, `min_`, `under`, `starts`, `open_`, `any_`.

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

## LangGraph vs Google ADK vs Handfast

They answer different questions. LangGraph and ADK decide **what the agent does next**. Handfast decides
**whether a given action may happen**. That is why the useful comparison is each framework alone against the
same framework with Handfast, plus Handfast in a plain loop.

| | LangGraph 1.3 | Google ADK 2.17 | Handfast |
|---|---|---|---|
| Purpose | Agent graphs, state, checkpoints | Agents, sessions, tools, deployment | A fixed gate in front of actions |
| Runs the model and the loop | Yes | Yes | No. Use it with either, or your own loop |
| Human approval | `interrupt` / human-in-the-loop middleware: yes or no on a tool call | Tool confirmation: yes or no | Signed approval bound to the exact action digest and to the card that was shown ([test](tests/test_oversight.py)) |
| Tracks where a value came from | No | No | Labels on every value; outside text cannot fill a control value ([test](tests/test_guard.py)) |
| Limits per task (calls, sums) | Write it yourself | Write it yourself | Budgets in the charter, counted by the gate, also for parallel calls |
| Parallel tool calls | Run as issued | Run as issued | Judged as one batch before any starts |
| Sub-agents | Same rights as the parent unless you code it | Same | A child permit can only narrow the parent's ([test](tests/test_protocol.py)) |
| Stop | Cancel the run | Cancel the run | Stop a task or a branch; report what is still open |
| Evidence | Traces | Traces, events | Hash-chained receipts, signed bundle, `handfast verify` |
| What the model learns on refusal | Whatever your tool returns | Whatever your tool returns | A fixed sentence, never the reason |
| If the guard code crashes | Not applicable | Not applicable | The action is denied |

### The comparison you can run

```bash
uv run python examples/compare.py
```

Four scripted scenarios, five arms, all local. In three scenarios the scripted model plays a model that was
taken in by text inside an invoice. Result of the run (also checked by
[`tests/test_examples.py`](tests/test_examples.py)):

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

The verifier recomputes the digest from the call as it arrived, walks the grant chain from the root,
and checks audience, time, single use and the stop status. It is wired into:

- **MCP** (`handfast.profiles.mcp.HandfastServerMiddleware`): the envelope travels in `_meta`.
- **A2A** (`handfast.profiles.a2a.HandfastServerPlugin`, experimental): the envelope travels in request metadata.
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

Reviewed manifests for ten kinds of tool are in [`manifests/`](manifests/): files, git, mail, calendar,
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

## Limits you should know

- Handfast controls actions. It does not stop a model from saying something wrong to the person.
- A wrong manifest (a control value marked as content) weakens the gate for that tool. Manifests need review.
- In advisory mode the agent process can call a tool directly and skip the guard. Only the gateway, which
  holds the credential, closes that.
- The A2A profile is experimental and tested in one process only. Postgres is not supported.
- No run against a live model has been made. See [`PROGRESS.md`](PROGRESS.md).

## Development

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy src/handfast
uv run pytest -q
uv run pytest -q tests/suite
```

Rules for contributors (people and agents) are in [`AGENTS.md`](AGENTS.md).
