# Handfast

**A safety layer for AI agents that sits beside LangGraph and Google ADK, plus a profile that carries the same limits when agents talk over MCP and A2A.**

> **Status: design only.** There is no code yet. Results in these documents come from checking the rules on paper, not from running agents. *Handfast* is a working name.

An agent can be talked into things, can go too far on its own, and often cannot show who allowed what. Handfast does not try to make the model wiser. It puts a small piece of fixed code in front of every action and asks four things the model cannot fake:

1. **Origin:** who wrote this value, you or a web page?
2. **Agreement:** is it inside what you signed, to the exact amount and recipient?
3. **Checks:** did the tests and approvals really run?
4. **Liveness:** is it still wanted, or did you press stop?

If one answer is missing, nothing happens.

## In one example

Your agent pays invoices. A supplier's mailbox is hacked, and this month's PDF has a new bank account. There is no command in it, so an injection filter finds nothing.

| | Normal agent | With Handfast |
|---|---|---|
| Reads the PDF | Copies the new account into the payment | Marks everything from the PDF as outside text |
| Prepares the payment | Shows "Pay ACME, 1,200 EUR, NL99..." and a busy clerk clicks yes | The account is not in the signed charter and came from outside. Refused, with no question |
| Afterwards | The money is gone | The clerk sees it in the end summary and can call the supplier |

```python
agent = create_agent(model=model, tools=tools,
                     middleware=[HandfastMiddleware(guard)])     # LangGraph
app   = App(name="payer", root_agent=root,
            plugins=[HandfastPlugin(guard)])                     # Google ADK
```

## The 15 problems it addresses

| Hijacking | Oversight | Authorization |
|---|---|---|
| [1.1 Text passes for the user](04-hijacking.md#11-text-can-pass-for-the-user) | [2.1 Limits never written down](05-oversight.md#21-the-limits-were-never-written-down) | [3.1 A stranger's agent](06-authorization.md#31-a-strangers-agent-cannot-show-whose-it-is) |
| [1.2 Planted content chooses the action](04-hijacking.md#12-planted-content-chooses-the-action) | [2.2 Approval without judging](05-oversight.md#22-people-approve-without-judging) | [3.2 Exact limits do not reach the service](06-authorization.md#32-exact-limits-do-not-reach-the-service) |
| [1.3 Data leaves by an allowed route](04-hijacking.md#13-private-data-leaves-by-an-allowed-route) | [2.3 The agent writes the evidence](05-oversight.md#23-the-agent-writes-the-evidence) | [3.3 Delegation loses the limits](06-authorization.md#33-delegation-loses-the-person-and-the-limits) |
| [1.4 A hostile tool is obeyed](04-hijacking.md#14-a-hostile-tool-is-obeyed) | [2.4 Checks follow the session](05-oversight.md#24-checks-follow-the-session-not-the-work) | [3.4 Stopping does not stop](06-authorization.md#34-stopping-does-not-stop) |
| [1.5 The untrusted mark is lost](04-hijacking.md#15-the-untrusted-mark-is-lost) | [2.5 It already happened](05-oversight.md#25-the-action-has-already-happened) | [3.5 No agreed proof](06-authorization.md#35-no-agreed-proof-after-a-loss) |

It addresses all 15. It does not solve all 15. The [critical analysis](10-critical-analysis.md#105-how-far-each-problem-is-addressed) says how far each one gets.

## What is in the SDK

| Part | What you get |
|---|---|
| **Charter** | What the person agreed to: exact values, budgets, bans, approvers, expiry |
| **Labels and handles** | Where every value came from, kept through memory, summaries and helpers |
| **Gate** | Ten fixed rules (G0 to G9). No model decides |
| **Tool pins and manifests** | A tool that changes stops working until someone has looked |
| **Approval cards** | Written by code, tied to one exact action, usable once |
| **Outbox and undo** | Irreversible actions wait for their checks |
| **Grants** | Helpers can only get less than their parent |
| **Stop** | One switch for the task and everything it started, with a list of what is not confirmed |
| **Receipts and bundle** | Evidence written by the gateway, not by the agent |
| **Gateway** | Holds the real credentials outside the agent |
| **Doctor** | Shows what is *not* covered |
| **Profile** | The same facts in MCP and A2A metadata |

## What the paper tests say

Across 202 cases and 466 checked decisions, the current rules differ from what a sensible person would want in 22. Two of those are harmful actions let through: a lie inside a permitted mail, and a person who sees the truth and still says yes. Twelve are honest steps treated too strictly. The other eight were still stopped, by a different verdict. A modelled normal agent let 73 harmful decisions through. These cases were chosen, not sampled, and no real agent was run. [Details](09-cases-and-stress-tests.md)

**The biggest open question is whether people can still get work done with it.** The build plan tests that before anything else.

## What it will not do

It cannot spot a lie in ordinary text, prove a tool is honest, make a person think before clicking yes, see actions made with keys it does not hold, undo a sent mail, or decide who pays.

## Read next

| | Document | For |
|---|---|---|
| 1 | [SDK or protocol, and is it new?](01-decision-and-novelty.md) | Deciding whether to build it |
| 2 | [Concepts and architecture](02-concepts-and-architecture.md) | The idea in ten minutes |
| 3 | [Gate rules](03-gate-rules.md) | The exact specification |
| 4 | [Hijacking](04-hijacking.md) | Problems 1.1 to 1.5, with features and tests |
| 5 | [Oversight](05-oversight.md) | Problems 2.1 to 2.5 |
| 6 | [Authorization](06-authorization.md) | Problems 3.1 to 3.5 |
| 7 | [Protocol profile](07-protocol-profile.md) | What goes over the wire |
| 8 | [Usage guide](08-usage-guide.md) | How a developer uses it |
| 9 | [Cases and stress tests](09-cases-and-stress-tests.md) | Where a normal agent fails |
| 10 | [Critical analysis](10-critical-analysis.md) | What is weak |
| 11 | [Build plan](11-build-plan.md) | Milestones and stop limits |
| 12 | [Plan for Devin](devin/devin-plan.md) and [prompt for Devin](devin/devin-prompt.md) | Handing the build to Devin |

Research notes and earlier drafts are in [working/](working/). They are kept as a record. Where they differ, documents 1 to 11 win.
