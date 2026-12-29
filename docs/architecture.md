# Architecture

![Handfast architecture: the line you add, the options and functions for each of the three problems, and the checks on the receiving side](architecture.svg)

The options are explained one by one in the [guide](guide.md#the-one-line-plugins).

## Where to import it

| What | Import |
|---|---|
| The one line | `from handfast.langgraph import Handfast` or `from handfast.adk import Handfast` |
| Extra: sign, and check on the other side | `from handfast.mcp import Handfast, HandfastServer`, or `handfast.a2a` ([how](other-agents.md#signed-proof)) |
| Limits, `Guard`, `Charter`, `Permit`, `Signer`, `Trust` | `from handfast import max_, under, Guard, Charter, Permit, Signer, Trust` |
| `QuarantinedReader` | `from handfast.hijacking import QuarantinedReader` |
| `issue_grant` | `from handfast.authorization import issue_grant` |
| `seal` | `from handfast.profiles.envelope import seal` |
| `Verifier`, `Gateway` | `from handfast.verifier import Verifier`, `from handfast.gateway import Gateway` |

`plugin` is the `Handfast(...)` you made. `plugin.guard(id)` gives the `Guard` of one conversation, and that has the functions
written as `guard.…` in the picture. The `id` is the LangGraph `thread_id`, or `"app/user/session"` in Google ADK.

The commands `doctor`, `parked`, `stop` and `bundle` work on a task with its own charter file, not on the conversations of the
one-line plugins. For those, use `plugin.stop(id)` and `plugin.guard(id)`.

## One action, from start to end

1. **You agree once.** A charter names the tools, the values, the totals and the end date.
2. **The agent works as before.** It plans in LangGraph, Google ADK or your own loop. Content from outside is marked as untrusted
   when it enters.
3. **Each tool call goes through the gate.** The gate looks at where the values came from, what was agreed, which checks passed
   and whether the task is still running. The answer is `allow`, `ask`, `hold` or `deny`.
4. **With signing on, an allowed action gets an envelope:** the grants, the origin labels and a fingerprint of the exact action, signed.
5. **The receiving side can check it again,** with its own description of its tools. It does not need to trust the agent.
6. **Both sides keep a record.** Receipts are linked, and a signed bundle can be checked later.

## Where each part lives

| Part | What it offers | Code |
|---|---|---|
| Plugins | The one line for LangGraph and Google ADK, on shared rules | [`langgraph.py`](../src/handfast/langgraph.py), [`adk.py`](../src/handfast/adk.py), [`plug.py`](../src/handfast/plug.py) |
| Adapters | The same for a guard you built yourself, with a signed charter | [`adapters/`](../src/handfast/adapters) |
| Guard | The API for your own loop | [`guard.py`](../src/handfast/guard.py) |
| Hijacking | Origin labels, handles, a reader with no tools, clean forks | [`hijacking/`](../src/handfast/hijacking), [`core/labels.py`](../src/handfast/core/labels.py) |
| Oversight | Charter, approval cards, checks, receipts, evidence, `doctor` | [`oversight/`](../src/handfast/oversight) |
| Authorization | Signed grants that only get narrower | [`authorization/`](../src/handfast/authorization), [`core/grants.py`](../src/handfast/core/grants.py) |
| Gate | One decision from fixed rules | [`core/gate.py`](../src/handfast/core/gate.py) |
| Envelope | The signed object that travels | [`profiles/envelope.py`](../src/handfast/profiles/envelope.py) |
| MCP and A2A | One middleware, one plugin for each side | [`profiles/`](../src/handfast/profiles) |
| Verifier | The checks on the receiving side | [`verifier/`](../src/handfast/verifier) |
| Gateway | Holds the credentials, runs each step once | [`gateway/`](../src/handfast/gateway) |
| Store | Memory or SQLite | [`store/`](../src/handfast/store) |
| Manifests | Ready descriptions for ten kinds of tool | [`manifests/`](../manifests) |

## Three ways to run it

| | What runs | Holds against |
|---|---|---|
| **In the agent** | Middleware or plugin only | A model that was misled. Hostile code in the same process can go around it |
| **With a gateway** | The gateway holds the credentials | Anything that needs those credentials |
| **Between services** | The receiver checks the envelope | The same, on the receiver's side. What the other side says about itself stays its claim |

A2A support is experimental. What is not built yet is listed in [PROTOCOL.md](../PROTOCOL.md#what-it-does-not-do-yet).
