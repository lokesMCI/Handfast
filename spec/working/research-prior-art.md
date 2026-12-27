# Prior art: who already combines hijacking, oversight and authorization controls

Checked 26 Dec 2026. Nothing here was installed or run; judgements rest on documentation.
**[O]** = README, spec or paper opened, at least in part. **[X]** = search extract only. **(own)** = the maker's own number.
The systems in `sub-problems/1-3` (CaMeL, SoundGate, PAuth, Attenu, AP2, Verifiable Intent, AgentCore) are scored here but not described again.

## 1. Bottom line

"One SDK covering all three areas" is **not new**. At least three projects already claim that breadth: Proof-Carrying Authority, Chio and Tessera. Two of them ship LangGraph and Google ADK adapters. A signed inter-agent header carrying both taint and authority is also published (AGENTGUARD, CONTINUITY). What I did not find is a vendor-neutral A2A v1 profile that binds the pieces across organisations that do not trust each other, with an open conformance and attack suite run on live models. That is an integration and evidence gap, not a missing invention.

## 2. Closest rivals

| System | What it is, date, licence, status | Wire format between organisations | Plugs into | Main holes seen |
|---|---|---|---|---|
| **Proof-Carrying Authority (PCA)** [O] | TypeScript core plus about 80 packages. Repo created 2026-10-11, v0.4.3, MIT, 0 stars in the indexed copy, "unaudited" | Yes. Proof per action, checkable offline; A2A adapter puts it in Task/Message `metadata` | `atlas-pca-langgraph`, `atlas-pca-google-adk`, CrewAI, Pydantic AI, MS Agent Framework, MCP, A2A | Many packages are "experimental". A bare verify call returns `allow: true` while revocation, plan and threshold are "not-enforced"; `requirePCA` fixes this. Dataflow needs correct tags. Revocation store is local and distribution is left to the user |
| **Chio** [O + X] | Rust kernel at the action point. Created 2026-04-23, Apache-2.0, "Research Preview", 6 stars | Yes. Capabilities, signed receipts, bilateral "treaties" between kernels | MCP, A2A, ACP, OpenAI; TS/Python SDKs. No LangGraph or ADK adapter seen | Only the mediated path is covered. "Checks after execution cannot reverse an external effect". No evidence of what an approver saw. Bilateral admission p50 2.288 s (own) |
| **Tessera** [O] | Python library plus Rust port. PyPI `tessera-mesh` 0.6.0, 2026-04-21, **AGPL-3.0-or-later** | Partly. `metadata["tessera_security_context"]` in A2A = delegation + provenance + labelled segments | 14 frameworks including LangGraph and ADK | The A2A helper takes one shared `delegation_key`, which suits one operator, not strangers. No chain narrowing, stop proof or approval evidence seen |
| **Mission-Bound Authorization** [X] | IETF individual drafts, about 50 documents, one author; OAuth draft -02 of 2 Nov 2026, runtime draft 13 Dec 2026 | Yes. OAuth, AuthZEN, signed evidence, cross-domain | Any OAuth resource; no framework adapter seen | States that it "provides no information-flow control". Unwind plans cover reviewed workflows only, not plans a model composes at run time. Orchestration part is experimental |
| **AGENTGUARD** [X] | arXiv 2612.17184, 10 Dec 2026 | Mediator-signed header: provenance, sensitivity, capability, taint; taint can only rise | Envoy/WASM mesh for MCP and A2A style traffic | One operator's mesh; no approval evidence. Quarantine about 40 ms p95 (own) |
| **CONTINUITY** [O] | arXiv 2609.05269, 4 Sep 2026 | Signed envelope, typed releases, permits, finality sink | None in production | 0 of 2,560 attack instances succeeded (own), but synthetic, no language model involved |
| **PCM, Proof-Carrying Messages** [O] | arXiv 2610.39109, 29 Oct 2026, with repo | Yes. A2A part `application/vnd.pcm+json` | A2A | No revocation in 0.1 (24 h cap), no taint. Accepted 10 of 712 false claims (own) |
| **Tenuo** [O] | Signed "warrants". Apache-2.0, PyPI 0.3.11, 13 Dec 2026 | Yes. Offline narrowing across organisations | LangGraph, ADK, CrewAI, AutoGen, OpenAI, MCP, A2A, Temporal | No taint. Limits apply per call, not to a running total. Offline checks cannot learn of revocation. In-process guard does not isolate |
| **Microsoft Agent Governance Toolkit (AGT)** [O] | MIT, Public Preview, 4.1.0, 11 Jun 2026 | Partly. Bridges and own wire protocol | LangGraph, ADK, OpenAI, CrewAI and others | See section 6. Says it does not detect indirect injection that corrupts reasoning, or correlate across sessions |

PCA's intent and wallet packages were seen only in the root package list; their own README URLs returned 404.

## 3. Other relevant systems

**Combined, smaller or narrower**
- **FIDES** (Microsoft Agent Framework) [O, docs 13 Nov 2026]: integrity and confidentiality labels; single-use approval of the exact call; labels from remote MCP servers may only restrict unless that server is trusted. Experimental, Python only, no delegation, one session.
- **DARC** [O, preprint 13 Aug 2026]: runtime contract holding objective, scope, **obligations, prohibitions**, budget, expiry and provenance. LangGraph adapter, transitive revocation, memory quarantine. One runtime, no cryptography. **Direct prior art for "the oversight duty travels with the delegation".**
- **Authenticated Workflows** [O, arXiv 2602.10465]: signed invocation and policy at prompt, tool, data and context; 9 adapters; 174 tests (own).
- **Agent Passport System** [O, Apache-2.0]: narrowing, revocation, taint across delegations, A2A bridge, IETF draft.
- **AGP** [O, Apache-2.0], **theAuth** [O, MIT], **Nucleus** [O, MIT/Apache; lists 22 open proof holes], **mandat** [X; calls itself integration, not invention], **agentid-core** [X; the approval must acknowledge untrusted input], **delegus** [X; budget pooled across sibling agents]. Each mixes taint or labels, delegation, approval and receipts.
- **cA2A** [X, 0.3.1, 27 Sep 2026]: narrowing delegation, attestation and per-hop provenance as a profile on A2A.
- **MNKI Agent Trust** [X, Apache-2.0, 0.3.0]: profile on A2A/MCP with permits and cross-organisation revocation.
- **Distributed Sentinel** [X, arXiv 2604.22879]: signed taint token across domains.
- **AgentCap** [X, arXiv 2611.00729]: argument provenance plus budgets plus delegation at MCP.

**Narrow components**

| Component | Contribution | Limit |
|---|---|---|
| NeMo Guardrails (Apache-2.0, 0.25.0) | Input, output and tool rails | Mostly detection; no delegation |
| OpenShell (Apache-2.0, 0.1.14) | Kernel sandbox, egress policy, credentials injected outside the agent | Single host. Good base layer |
| LlamaFirewall (1.0.3, May 2025) | PromptGuard 2, AlignmentCheck, CodeShield | Detection; bypassed (section 6) |
| Invariant Guardrails (0.3.5, Jul 2025; Snyk) | Flow rules over tool traces | One operator, hand-written rules |
| OpenAI Guardrails (MIT, 0.3.6, preview); Guardrails AI (Apache-2.0) | Input/output validation | No authority model |
| CaMeL repository | Data-flow interpreter | Research artefact, "might not be fully secure", unmaintained |
| Progent (arXiv 2504.11703) | Privilege policy per tool call | Research repository; no transport |
| AgentCore Policy/Cedar, SoundGate, PAuth, Attenu, AP2, Verifiable Intent | See `sub-problems/` | Each covers one area well |

**A2A.** The extensions list (verified 4 Dec 2026) shows **no Official extension yet** [O]. Secure Passport and Traceability are samples; AP2 is independent. Open proposals overlap this project heavily [X]:
- #2041 `dataTaint`: advisory labels, unsponsored, one-operator fleets, not for malicious agents.
- #2585 delegated-authority evidence: verdicts preserved / violated / unresolved.
- #2576 verifiable task evidence, based on SCITT.
- #2250 Sanction Gate: reversibility classes R0-R3, named human sanction, evidence kinds.
- #1324 saga compensation.

**IETF and receipts** [X].
- `draft-malhotra-scitt-oar-01` (25 Nov 2026): approval binding with a commitment to **what the approver was shown**, plus outcome confirmation.
- `draft-ding-agentproto-governed-tool-invocation-00` (1 Dec 2026): side-effect classes, delegation, mandatory approval for the top class, receipts.
- `draft-tonyai-a2a-trust-04` (27 Nov 2026): cross-organisation grants and revocation; excludes human oversight.
- `draft-paxton-aicp-00`: cancel must report effect state.

**Stop proof** [X]. AckDiff (SSRN 7447560) already proposes an A2A cancellation receipt. In its tests only one order worked: revoke, cancel root and child, fence, then termination evidence (1,049 trials, own). Root-scoped quiescence (2609.21284) is related.

## 4. Coverage matrix

**Y** = documented mechanism addresses it within stated limits. **P** = partly, optional, detection only, or experimental. **–** = none seen. "–" means not seen, not proven absent. No row was tested.

| System | 1.1 role | 1.2 planted | 1.3 exfil | 1.4 tools | 1.5 mark | 2.1 limits | 2.2 stamp | 2.3 evidence | 2.4 session | 2.5 undo | 3.1 stranger | 3.2 exact | 3.3 chain | 3.4 revoke | 3.5 proof |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PCA | – | P | P | – | P | P | P | P | P | P | Y | Y | Y | P | Y |
| Chio | – | P | P | P | Y | – | P | Y | P | P | P | Y | Y | P | Y |
| Tessera | – | Y | P | P | P | – | P | P | P | P | P | P | P | – | P |
| Mission-Bound (spec) | – | P | P | P | – | Y | P | Y | P | P | P | Y | Y | P | Y |
| AGENTGUARD | – | P | P | – | Y | – | P | P | P | P | P | P | Y | P | P |
| CONTINUITY | – | Y | P | P | Y | – | – | P | P | P | P | Y | Y | P | P |
| PCM | – | – | – | – | – | – | P | Y | P | – | P | P | Y | – | Y |
| Tenuo | – | – | P | – | – | – | P | P | – | – | Y | Y | Y | P | P |
| MS AGT | – | P | P | P | – | – | P | P | – | P | P | P | P | P | P |
| FIDES | – | Y | Y | – | P | – | P | – | – | P | – | – | – | – | – |
| DARC | – | – | – | – | P | P | – | – | P | – | – | P | Y | Y | P |
| Agent Passport | – | P | – | – | P | – | – | P | – | – | P | P | P | P | P |
| AgentCore/Cedar | – | – | P | – | – | – | – | P | P | – | – | Y | – | – | – |
| SoundGate | – | Y | P | – | P | – | P | – | – | P | – | P | – | – | – |
| CaMeL | P | Y | Y | – | – | – | – | – | – | – | – | P | – | – | – |
| Progent | – | P | P | – | – | P | – | – | – | – | – | P | – | – | – |
| PAuth | – | P | – | – | – | – | – | – | – | – | P | Y | P | – | P |
| Attenu | – | – | – | – | – | – | – | – | – | – | P | P | Y | P | P |
| AP2 / Verifiable Intent | – | – | – | – | – | P | P | – | – | – | P | Y | P | – | Y |
| Sanction Gate #2250 | – | – | – | – | – | – | P | P | – | Y | P | P | – | – | P |
| OpenShell | – | – | Y | – | – | – | P | P | P | P | – | P | – | – | – |
| NeMo / LlamaFirewall / OpenAI / Invariant | – | P | P | P | – | – | – | – | P | – | – | – | – | – | – |

**What the columns show**
- **1.1**: nobody fixes it outside the model. The best available is containment.
- **1.4**: scanning, pinning and drift checks only. No one proves that a new tool is honest.
- **2.1**: thin. Only the Mission drafts (specification) and PCA's intent prototype treat eliciting unstated limits as a step.
- **2.2**: many bind the approval to the action; few record what was shown; none shows that a person understood it.
- **3.2 and 3.3**: crowded. Do not rebuild.
- **3.4**: many stop new actions; very few prove that effects already in flight have ended.

## 5. Novelty verdict

**Not novel; do not claim:**
- An SDK with LangGraph and ADK adapters.
- Taint labels, or taint and authority in one signed envelope.
- Narrowing chains; pooled budgets; cascade revocation.
- Exact-action, single-use approvals; a "what was shown" commitment.
- Reversibility classes; unwind plans; cancellation receipts.
- Obligations inherited on delegation (DARC).
- Three-valued verdicts; signed receipts or SCITT.
- "Covers hijacking, oversight and authorization" as a slogan.

**Not found done together (moderate to low confidence):** one open A2A v1 profile in which a single fail-closed envelope
1. joins a value's origin to authority, so untrusted origin lowers what the *receiving organisation* will permit;
2. carries the oversight duty as a caveat that can only tighten, and returns evidence that the check ran at the receiver, with explicit "unobserved" gaps;
3. chooses hold or release by reversibility class;
4. binds the approval to what was shown;
5. returns a closure receipt from effect sinks across the whole delegation tree after revocation;

with LangGraph and ADK adapters, a public conformance suite, and adaptive attacks on live models.

| Candidate claim | Confidence it is open | Nearest threat |
|---|---|---|
| All fifteen in one SDK | **Very low; drop it** | PCA, Chio |
| Taint lowers authority across an organisation boundary | Low | Chio treaties, CONTINUITY, AGENTGUARD |
| Proof that an inherited check ran at the receiver, with declared gaps | Moderate | Mission evidence, PCM |
| Closure proof over a cross-organisation tree | Low to moderate | AckDiff, quiescence work, Mission orchestration |
| Independent open breakage suite across these 15, comparing existing products | Moderate | AMEP vectors (403), PCA control-evals, AGT conformance tests |

**Best framing:** "an open profile, reference SDK and breakage suite that make existing pieces work together", not "a new protocol". Support for the gap comes from surveys [X]:
- A 2026 review of 58 studies found delegation and recovery least covered (doi 10.62762/jrsc.2026.526903).
- A second review found no architecture meeting all seven of its requirements (2609.15906).
- "Acceptance Is Not Action" reports that approval and action controls often fail to compose.

**What could overturn this verdict:**
1. Reading Chio's protocol and treaty documents for influence labels passed between kernels.
2. Reading PCA's dataflow, A2A and intent-evidence source.
3. The full Mission-Bound family, especially cross-organisation delegation, containment and orchestration.
4. The MNKI and cA2A specifications.
5. A patent search, and vendors' private products. Neither was done.

## 6. Lessons from documented failures

| Failure | Source | Design rule |
|---|---|---|
| "Governed" by import only; engine unreachable led to allow (disputed); audit in memory; handshake replay | Periculo's 15 vectors against AGT [X] | Refuse to start without an enforcement point; ship a `doctor` command that proves a blocked call is blocked |
| Empty policy allows; Cyrillic letter in an approval key; non-boolean "true" accepted; intent reused by another agent | AGT PR #2644 [X] | Default deny; strict schema, ASCII keys, exact types; bind approval to agent, audience and nonce |
| Omitted optional limit became wider authority | DARC; Agent Passport erratum [O] | Missing field means most restrictive. Narrowing must compare **every** field |
| "Allow" while checks were not enforced | PCA core [O] | Never return a bare allow; list unchecked items and deny when a required one is missing |
| Shared HMAC key let an intermediary change EUR 120 to EUR 9,000 | Secure Passport evaluation, 2611.07050 [X] | Asymmetric signatures per hop; sign the exact values |
| Detectors beaten by adaptive attacks (PromptGuard 94%, Model Armor 90%); stacking did not fix it | "The Attacker Moves Second" [X] | A detector may tighten, never grant |
| Self-reported provenance or labels | Several | Labels are set by the enforcement point; remote labels only restrict |
| Taint creep blocks useful work | FIDES [O] | Typed, bounded release of one value to one field |
| Offline tokens cannot see revocation | Tenuo [O] | Short life for irreversible classes plus an online check at the sink |
| Guard in the agent's own process | AGT, Tenuo [O] | Credentials and final check live outside the agent; call in-process mode "advisory" |
| Good actions add up to a bad result | Mission runtime draft [X] | Cumulative budgets and cross-session flow state |

**No protocol can solve these:** model-level role confusion; the honesty of a new tool; a dishonest partner agent that drops labels before sending; whether a human understood; undoing a third party's effect; who pays. The documentation should say so.

## 7. Worth borrowing

- **Authority:** build on Tenuo warrants (Apache-2.0) or make the token pluggable. Accept Mission references and AP2 mandates rather than competing.
- **Untrusted data:** CONTINUITY typed releases; FIDES restrict-only remote labels and hiding of variables; Chio labels that survive restart, memory and mailbox, checked when the action commits.
- **Oversight duties:** DARC's closed vocabulary of obligations and prohibitions, tighten-only.
- **Approval:** OAR display commitment; PCA fixed templates with no agent-written text, question caps and attention checks; agentid's "acknowledge untrusted".
- **Limits never stated:** PCA boundary questions; Mission shaping.
- **Evidence:** PCM's log the agent cannot write, and proven / unproven / failed; #2585's "unresolved".
- **Stopping:** AckDiff's order; Mission unwind plan written before execution; Sanction Gate rule that an unknown class is gated.
- **Isolation:** OpenShell credential custody.
- **Process:** publish a limitations file, as AGT does. Work with the authors of #2041, #2250 and #2585 and seek an A2A sponsor, instead of adding a rival proposal.
- **Licence warning:** Tessera is AGPL. Do not copy its code into a permissive SDK.

## 8. Names

**Taken on PyPI:** warrant, provenant, writ, mandate, agentseal (an AI-agent security toolkit), tenure, causeway, keel, bulwark, lineage, warden, countersign, hallmark, assay, surety.
**`tether`:** free on PyPI, but taken on npm, used by at least two agent-safety products and by the stablecoin. Avoid.
**Also avoid (in use):** holdfast, belay, fairlead, stanchion, tripline, sealwright, halyard, safeconduct, waybill, bailiff, tessera, chio, tenuo, mandat.
**No PyPI package found on 26 Dec 2026:** **handfast** (also none on npm), handrail, tetherline, laissezpasser, escrowed, guyrope, sluicegate, billoflading, chainhold, tricord, triguard, threefold.
Only `handfast` was checked on npm. GitHub organisations, domains and trademarks were not checked. An empty registry page does not guarantee that a name can be registered.

## 9. Sources

- PCA: github.com/Atlas-Authorization/pca (README, ECOSYSTEM.md, docs/README.md, packages pca-a2a, pca-revoke, pca-dataflow, pca-control-evals) [O]
- Chio: github.com/backbay-labs/chio [O; delegation, approval and bridge documents X]
- Tessera: github.com/kenithphilip/Tessera, `src/tessera/a2a.py` [O]; pypi.org/project/tessera-mesh
- Mission-Bound: mcguinness.github.io/mission-bound-authorization (runtime, architecture, orchestration) [X, long]
- AGENTGUARD arxiv.org/abs/2612.17184 [X]; CONTINUITY arxiv.org/abs/2609.05269 [O]; PCM arxiv.org/abs/2610.39109 and github.com/Cygnux-Labs/PCM-protocol [O]
- Tenuo: github.com/tenuo-ai/tenuo, docs/security.md [O]
- AGT: github.com/microsoft/agent-governance-toolkit, docs/LIMITATIONS.md [O]; FIDES: Microsoft Learn, Agent Framework [O]
- DARC: Research Square rs-10533072 [O]; Authenticated Workflows arxiv.org/abs/2602.10465 [O]
- Agent Passport: agent-passport.org [O]; AGP: github.com/cunardai/agp-protocol [O]; cA2A: github.com/agentrust-io/ca2a [X]
- A2A extensions list: a2a-protocol.org [O]; proposals: github.com/a2aproject/A2A, numbers above [X]
- IETF drafts: datatracker.ietf.org, by the names above [X]
