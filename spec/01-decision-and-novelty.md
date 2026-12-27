# 1. SDK or protocol, and is it new?

## 1.1 The decision

**Both, in this order: an SDK first, then a thin protocol profile on MCP and A2A, with a public test suite beside them.**

| Option | For | Against | Verdict |
|---|---|---|---|
| Replace LangGraph and ADK with our own framework | Full control | Teams would have to rewrite their agents. Most of the 15 problems sit at the point of action, not in the framework | No |
| New protocol instead of A2A | Clean design | Needs two sides to adopt it. A2A already has an extension slot and says authorization details belong there | No |
| SDK beside LangGraph and ADK | Works for one team on day one. Both have hooks before and after every tool call | Hooks run in the agent's own process, so hostile code can walk around them | **Yes, with a gateway outside the process** |
| Profile on MCP and A2A | Limits, origin and stop reach the other side | Worth little until a second organisation uses it | **Yes, later** |

The earlier research suggested that six problems (1.5, 2.4, 3.1, 3.2, 3.3, 3.4) are about work crossing to another session, agent or company. That held up only in part. For 1.5, 2.4, 3.3 and 3.4, crossing to another **session or helper inside one company** is already covered by the SDK and gateway. Only 3.1, and the outside half of 3.2, 3.3 and 3.4, need the protocol. That is one more reason to build the SDK first.

## 1.2 How the user's picture maps to it

| You asked for | Where it is |
|---|---|
| Hijacking, oversight and authorization as three parts | `handfast.hijacking`, `handfast.oversight`, `handfast.authorization` |
| All 15 problems addressed | Documents 4, 5 and 6, one section each |
| Sits with LangGraph and Google ADK | Adapters for both, documents 7 and 8 |
| Works when agents talk to each other | The profile, document 7 |
| Cases where a normal agent fails | Document 9 and `cases/breakage-suite.json` |

## 1.3 Is it new? Mostly not

The research agent looked at 22 systems and the critic then tried to kill every claim. **The idea of one SDK for all three areas is not new, and neither is any single mechanism in it.**

| Closest system | What it already has | What we did not find in it |
|---|---|---|
| **Proof-Carrying Authority** (MIT, October 2026) | Packages for LangGraph, ADK and A2A. The receiver classifies where each important value came from, and a doubtful value triggers a question | The agent declares its own inputs. No origin labels found in its A2A package. Unaudited, no visible users |
| **Chio** (Apache-2.0, research preview) | A Rust kernel at the point of action, signed receipts, treaties between two kernels, a LangGraph package | Origin labels passed between kernels |
| **Tessera** (AGPL) | Taint labels, delegation, 14 frameworks | Shared key between agents, so not for strangers. **Do not copy its code into a permissive project** |
| **Mission-Bound Authorization** (about 50 IETF drafts) | Oversight and authorization in great depth | Says it provides no information-flow control. We read extracts only |
| **Tenuo** (Apache-2.0) | Signed, narrowing permits for LangGraph, ADK, MCP and A2A | Origin labels, shared totals |
| **Microsoft FIDES** | Origin and reader labels in Agent Framework | Delegation, more than one session |
| **Das draft** (IETF individual draft, October 2026) | Origin lineage, stop closure, coverage proof | Running code. **The author says patent applications cover related material. Get legal advice before selling closure or coverage features** |

**What may still be open**

| Candidate | Confidence | Why |
|---|---|---|
| A neutral public test suite for these 15 problems that compares existing products on live models | Moderate | We found several projects testing themselves, and none comparing the others |
| Origin labels set *outside* the agent, shown working over A2A between two organisations | Low to moderate | The idea exists. We did not find it shown |
| Two independent implementations that pass the same stop-and-closure test | Low to moderate | Drafts exist, no shared test |

"Not found" is not proof. No patent search was done, private products were not visible, and Mission-Bound was read only in extracts.

## 1.4 So why build it?

The critic's advice was to go narrower: build the test suite and a small runtime, and do not start a new protocol now. **We follow that for the order of work, and keep the full 15-problem design as the target.** The honest pitch is:

> A small kernel that one reviewer can check, for people already on LangGraph or ADK, with a public suite that shows what it stops and what it does not.

**Best argument for building:** the closest rivals are weeks or months old, unaudited and spread over many packages. Trust is still open.

**Best argument against:** LangChain and Google are adding "good enough" approvals to their own frameworks, and most teams may stop there. The first milestone tests exactly that comparison.

## 1.5 The name

**Handfast** is a working name, an old word for a firm agreement. It was free on PyPI and npm on 26 December 2026. Trademarks, web domains and GitHub names were not checked.
