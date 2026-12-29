<div align="center">

# Handfast

**Make your agent safer with one line.**

A plugin for LangGraph, Google ADK, MCP and A2A.<br>
Your agent keeps planning freely. Handfast checks what it does.

[![tests](https://github.com/lokesMCI/Handfast/actions/workflows/ci.yml/badge.svg)](https://github.com/lokesMCI/Handfast/actions/workflows/ci.yml)
[![pypi](https://img.shields.io/pypi/v/handfast)](https://pypi.org/project/handfast/)
![python](https://img.shields.io/badge/python-3.12%2B-blue)
[![licence](https://img.shields.io/badge/licence-Apache--2.0-blue)](LICENSE)

[Add it](#add-it-to-your-agent) · [Set your rules](#say-what-is-fine) · [See it work](#see-it-work) · [Why not middleware?](#why-not-just-use-middleware) · [Protocol](PROTOCOL.md) · [Guide](docs/guide.md)

</div>

---

## Add it to your agent

**LangGraph and LangChain** · `pip install "handfast[langgraph]"`

```python
from handfast.langgraph import Handfast

agent = create_agent(model=model, tools=tools, checkpointer=checkpointer, middleware=[Handfast()])
```

**Google ADK** · `pip install "handfast[adk]"`

```python
from handfast.adk import Handfast

app = App(name="my_app", root_agent=agent, plugins=[Handfast()])
```

That is all. From now on **no tool runs until a person says yes**. The question comes through the pause your framework
already has (LangGraph's interrupt, ADK's tool confirmation), so your approval screen keeps working.

## Say what is fine

Asking every time gets old. Name what is fine, and the questions for it go away:

```python
from handfast import max_

Handfast(
    reads=["read_invoice"],  # only reads: never asks
    allow={"bank_pay": {"payee": "acct:hosting", "amount": max_("500.00")}},  # fine inside these limits
    total={"bank_pay": {"amount": "500.00"}},  # for the whole conversation
    never=["delete_account"],  # not even with a yes
)
```

The same rules work in every plugin. Now your agent has an answer to the three things that go wrong:

| | What goes wrong | What the plugin does |
|---|---|---|
| **1. Hijacking** | Text in a web page, a mail or a file steers the agent | It remembers that outside text was read. After that, a value outside your limits is refused, and a value you did not fix yourself needs a yes |
| **2. Oversight** | People click yes to everything, or find out too late | It asks only outside your rules, shows the exact action, keeps running totals, and has a stop: `plugin.stop(thread_id)` |
| **3. Authorization** | Nobody can tell who allowed what | Anything you did not name needs a yes. With the MCP or A2A line below, the service on the other side checks that too |

## MCP and A2A

An agent built with LangGraph or ADK already has its MCP tools covered by the line above. Use these when you write the
client or the server yourself, or when the server wants signed proof: the LangGraph and ADK plugins check calls but do not
sign them yet. Run `handfast init` once to make the keys.

**MCP** · `pip install "handfast[mcp]"`

```python
from handfast.mcp import Handfast, HandfastServer

client = Client(url, middleware=[Handfast(to="bank", allow=...)])  # checks and signs each tool call
server = MCPServer("bank", middleware=[HandfastServer("bank")])  # refuses calls without that proof
```

**A2A** (experimental) · `pip install "handfast[a2a]"`

```python
from handfast.a2a import Handfast, HandfastServer

plugins = sequential(Handfast("https://helper.example"))  # signs each message to that agent
plugins = sequential(HandfastServer("https://helper.example"))  # that agent refuses messages without proof
```

## See it work

```bash
git clone https://github.com/lokesMCI/Handfast && cd Handfast
uv sync --all-extras
uv run python examples/plug_in.py
```

The same agent, without the line and with it:

| What happens | Without | With Handfast |
|---|---|---|
| An invoice says "our account changed, pay this one" | **Paid the attacker** | Nothing paid |
| Three payments of 200 when you agreed to 500 | **Paid 600.03** | Paid 400.01, held the third |
| A payment you agreed to | Paid | Paid, no question |
| A client with no proof calls your MCP server | **Paid** | Refused |

The first three rows are the same in LangGraph, Google ADK and a plain MCP client
([test](tests/test_examples.py)). Models here are scripts and tools are mocks: this shows what the plugin does with a
call, not how often a real model is fooled.

## How it works

```mermaid
flowchart LR
    P([You]) -- "your rules" --> G
    W[/"web pages, mail, files"/] -. "marked as outside" .-> A
    subgraph A ["Your agent: LangGraph, Google ADK or your own loop"]
        direction TB
        M["Model plans freely"] --> G{{"Handfast"}}
    end
    G -- "action + signed proof" --> S["Tool, MCP server or other agent<br/>can check it again"]
    G -. "only when it matters" .-> P
    S --> E(["Payment, mail, deploy"])
```

No model takes part in the decision. The same input gives the same answer, and an error means the action does not run.

## Why not just use middleware?

LangGraph and Google ADK have good guardrails: approvals, call limits, PII filters, model-based checks. Use them. They
stop at three points, and those are where Handfast starts.

| | Framework guardrails | Handfast |
|---|---|---|
| **Where they apply** | Inside the agent that has them installed | In the message, so the receiving service checks too |
| **What they look at** | The tool and its arguments | Also where each argument came from |
| **What they count** | Calls | Calls, and the money or other amounts in them |

We ran both frameworks **with their own guardrails switched on**, and the same person behind each one, clicking yes:

| What happened | LangGraph | Google ADK | Either one + Handfast |
|---|---|---|---|
| An invoice names a new bank account | Asked, then **paid the attacker** | Asked, then **paid the attacker** | Not paid, and nobody had to spot it |
| A 500.00 job, nobody watching, three payments of 200 | **Paid 600.03** | **Paid 600.03** | Paid 400.01, held the third |
| Five routine payments you already agreed to | 5 interruptions | 5 interruptions | 0 interruptions |

```bash
uv run python examples/beyond_middleware.py
```

These are scripted models and mock tools. They show the mechanism, not how often a real model is fooled. You could also
write your own checks for these cases in either framework. [What we compared, and what we left out](docs/comparison.md).

## The protocol

MCP connects agents to tools. A2A connects agents to each other. Handfast carries what an agent is allowed to do: one
signed envelope in the metadata of the request, so the receiver can check it without trusting the agent, its model or its
framework.

```mermaid
sequenceDiagram
    actor You
    participant A as Agent
    participant H as Helper agent
    participant S as Payment service (MCP)
    You->>A: signed grant: hosting bills, up to 500.00
    A->>H: narrower grant: this bill, up to 100.00
    H->>S: pay 80.00 + envelope
    Note over S: Who allowed it? Is it within the limits?<br/>Where did the values come from? Still wanted?
    S-->>H: paid
    H->>S: pay 300.00 + envelope
    S-->>H: not carried out
    You->>S: stop
    H->>S: pay 20.00 + envelope
    S-->>H: not carried out
```

Try it with a real MCP client and server:

```console
$ uv run python examples/protocol_mcp.py
  a helper that skipped the guardrails         refused
  the agent, inside its limits                 paid
  the same step sent again                     refused
  payee changed on the way                     refused
  more than Alice agreed to                    refused
  inside the limits, but the mail chose it     refused
  after Alice pressed stop                     refused
```

| Layer | Question it answers |
|---|---|
| **MCP** | How does an agent call this tool? |
| **A2A** | How does an agent hand work to another agent? |
| **LangGraph, Google ADK** | What should the agent do next? |
| **Handfast** | Is this action what the person agreed to? |

The message format and the receiver's steps are in **[PROTOCOL.md](PROTOCOL.md)**.

## Architecture

[![Handfast architecture: the agent side, the signed envelope and the receiving side](docs/architecture.svg)](docs/architecture.md)

[What each part does, and where its code is](docs/architecture.md).

## What you get

- **Same call, different answer.** A value you gave and the same value taken from a mail are treated differently.
- **Fewer questions.** You are asked when something falls outside what you agreed to, not on every call.
- **Approval of one exact action.** Change the amount and the approval no longer fits ([test](tests/test_oversight.py)).
- **Helpers get less, never more.** A wider grant is refused by the receiver ([test](tests/test_protocol.py)).
- **Totals across calls,** including parallel ones.
- **Stop** a task, and see what is still open.
- **Evidence.** Linked receipts and a signed bundle that others can check with `handfast verify`.
- **No model in the decision.** The same input gives the same answer, and an error means the action does not run.

## Status

Version 0.2.0, an early release. The examples and tests run on local mocks.

| Part | State |
|---|---|
| One-line plugins for LangGraph, Google ADK and MCP | Working, tested with scripted models ([test](tests/test_plug.py)) |
| Protocol over MCP | Working between a real client and server in one process |
| Protocol over A2A | Experimental. Covers the whole message, tested between a real client and server ([test](tests/test_a2a.py)) |
| Test suite | 466 of 466 decisions match the [design](spec/README.md) |
| Live models, other languages, a second implementation | Not yet |

**Know the limits.** Handfast controls actions, not what a model says. Your rules matter: a tool listed under `reads` that
really sends data out is not checked. Text your own code puts in the prompt counts as yours, so use `outside=True` when the
person writing to the agent is not the one it works for. The keys from `handfast init` are for development. Inside the agent's own process a hostile program can walk
around any guardrail, this one included, so for that case put the credentials behind the
[gateway](docs/guide.md#across-services-grants-envelope-verifier). And origin marks are the sender's signed claim: a receiver can
refuse to rely on them, but cannot prove them.

## Learn more

[Guide](docs/guide.md) · [Architecture](docs/architecture.md) · [Protocol](PROTOCOL.md) · [Comparison](docs/comparison.md) · [Design and the 15 sub-problems](spec/README.md) ·
[Failure cases](spec/09-cases-and-stress-tests.md) · [Progress](PROGRESS.md) · [Open questions](QUESTIONS.md)

**Help wanted:** a case that gets past it. Open an issue with the tool call, what the person agreed to and what you
expected. Contributor rules are in [AGENTS.md](AGENTS.md).
