# Handfast next to LangGraph, Google ADK, MCP and A2A

Checked in December 2026 against langchain 1.7.1, langgraph 1.3.6, google-adk 2.17.1, mcp 2.4.1 and a2a-sdk 1.4.1, by
reading the installed source and the public documentation. If something here is out of date, please open an issue.

## What the frameworks already have

| | LangGraph / LangChain | Google ADK |
|---|---|---|
| Ask a person | `HumanInTheLoopMiddleware`: approve, edit, reject or respond. `when` can decide from the arguments | `require_confirmation`, which can also be a function of the arguments |
| Count calls | `ToolCallLimitMiddleware`, per run and per thread | Write it in a callback or plugin |
| Filter content | `PIIMiddleware` | Model Armor plugin, Gemini as a judge, PII redaction plugin |
| Let a model judge the risk | `AutoModeMiddleware` (beta) | Gemini as a judge plugin |
| Notice a changed call | Not found | `ToolCallIntegrityPlugin` stamps stored calls with a secret key |
| Your own checks | Any middleware | Any callback or plugin |

Sources: [LangChain guardrails](https://docs.langchain.com/oss/python/langchain/guardrails),
[LangChain built-in middleware](https://docs.langchain.com/oss/python/langchain/middleware/built-in),
[ADK safety](https://adk.dev/safety/).

These are useful, and Handfast works beside them. If one agent, in one process, with a person watching is all you have,
they may be enough.

## Where they stop

1. **They live in one agent.** A helper built without the middleware, or another program with the same credentials, is not
   covered. The service that gets the request cannot see that a check ever ran.
2. **They see the call, not its history.** `pay(acct:hosting, 130.00)` looks the same whether the person typed the amount
   or an invoice supplied it. We found no built-in tracking of where an argument came from in either framework.
3. **They count calls.** We found no built-in limit on a running total, such as 500.00 for the whole task.

You can write code for the second and third in either framework. The first needs something that both sides understand,
which is why Handfast is a protocol and not only a library.

## The test

[`examples/beyond_middleware.py`](../examples/beyond_middleware.py) runs three cases. The results are pinned in
[`tests/test_examples.py`](../tests/test_examples.py).

| Setup | Controls that were on |
|---|---|
| LangGraph | `HumanInTheLoopMiddleware` on the payment tool when a person is present, `ToolCallLimitMiddleware` with 5 calls |
| Google ADK | `require_confirmation` on the payment tool when a person is present |
| Either one with Handfast | Handfast only |

How to read it fairly:

- The person says yes to everything they are shown. A careful person might catch the changed account. Handfast does not
  put that question to them, because the account is outside what they agreed to and outside text was in play.
- In the second case nobody is there. The call limit is 5, because the task does not say how many payments it needs.
- In the third case LangGraph's `when` or a confirmation function could cut the questions, once you write the rule.
- We did not run the model-based checks (`AutoModeMiddleware`, Model Armor, Gemini as a judge). They need live models and may
  stop the first case.
- The models are scripts. This shows what each mechanism does with a given call, not how often real models fail.
- For Handfast, the bank tool is described as the company's own service, so its replies are not treated as outside text.

## MCP and A2A

| | Covers | Leaves open |
|---|---|---|
| **MCP** | Calling tools. OAuth says which client may use a server | Which values the person agreed to for this task, and where they came from. Tool annotations are [hints](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/schema/2026-07-28/schema.ts), not to be relied on from an untrusted server |
| **A2A** | Finding agents and passing tasks. Authentication is on the agent card | The scope, validity and withdrawal of an authorization ([section 7.6.4](https://github.com/a2aproject/A2A/blob/main/docs/specification.md#764-in-task-authorization-scope)) |
| **Handfast** | Those open parts, as metadata on the same requests | Transport, discovery and identity, which stay with MCP and A2A |

## Is this new?

The parts are not. Checked on 29 December 2026 from each project's own page. "Not mentioned" means only that: we did not test
these projects.

| | Origin of values | Totals across calls | Approval by a person | Proof for the receiver |
|---|---|---|---|---|
| **Handfast** | Outside text in the conversation; per value with `Guard` | Yes | Of one exact action | Optional, MCP and A2A |
| [Tenuo](https://github.com/tenuo-ai/tenuo) | Not mentioned | Not mentioned | Yes, signed | Yes. Signed permits that narrow, for LangGraph, ADK, MCP and A2A |
| [Microsoft Agent Governance Toolkit](https://github.com/microsoft/agent-governance-toolkit/blob/main/policy-engine/spec/SPECIFICATION.md), policy engine | Rules can use labels; the host tracks them | Not mentioned | Yes | Optional evidence, not checked by the runtime |
| [adk-ifc-guard](https://pypi.org/project/adk-ifc-guard/) | Outside text in the session, for ADK | Not mentioned | Not described | Signed taint headers for A2A, not tested over HTTP by its own account |
| [PCA for ADK](https://pypi.org/project/atlas-pca-google-adk/) | Not mentioned there | Not mentioned | Not mentioned | Yes. A proof for each action |

Two proposals for signed permission in A2A are open as well: [#2585](https://github.com/a2aproject/A2A/issues/2585) and
[#2725](https://github.com/a2aproject/A2A/issues/2725). If one of them is adopted, Handfast should use it.

So the honest claim is narrow: **we have not found another project that puts the agreement, the outside text and the running totals
behind one line for both LangGraph and Google ADK.** "Not found" is not proof. Earlier notes on 22 related systems are in
[spec/01](../spec/01-decision-and-novelty.md). If you want signed permits first, look at Tenuo.
