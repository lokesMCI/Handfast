# Handfast: feature list (SDK + A2A/MCP profile)

Input: `core-design.md` v0, `research-integration.md`, `research-prior-art.md`, sub-problems 1-3. Nothing was run. Every number in a target or acceptance test is **proposed**, not measured. Where the design is ambiguous, the row points to the fix in section 5 (C1...C22).

**Codes.** Where: `Core`; `LG` = LangGraph/LangChain adapter; `ADK` = Google ADK adapter; `GW` = gateway; `A2A`, `MCP` = profile; `SV` = service verifier. Priority: **v0.1** must, v0.2, later. Feasibility: **K** = known-feasible, the named hook exists in the code read; **S** = needs a spike; **R** = research. "Own" = no borrowed source recorded, not a claim that it is new.

Scope: v0.1 = advisory mode in both adapters, plus one small gateway (MCP proxy) so that enforced mode can be shown, plus an experimental profile carrying label, grant and stop. Everything cross-company is v0.2 or later.

---

## 1. Features per problem

### 1.1 Text can pass for the user
**What must be true:** no text, whatever role it claims, changes a gate verdict in the permissive direction.

| ID | What it does | Where | Pri. | Feas. | Source |
|---|---|---|---|---|---|
| F1.1-a | Channel labels. In: message and the channel that delivered it. Label by channel, never by wording. Out: Label stored by message ID | LG `wrap_tool_call` (`ToolMessage`, `Command`, list), `before_model`; ADK `on_user_message_callback`, `after_tool_callback` | v0.1 | K | FIDES |
| F1.1-b | Authority lookup. Gate reads authority only from a verified Charter, Grant or Approval; it has no input for chat text | Core | v0.1 | K | Own |
| F1.1-c | Pasted spans. The app marks pasted, forwarded or attached parts of a user message; they become `untrusted` | Core API; host UI must call it | v0.1 | K for API, S for UI (C6) | Own |
| F1.1-d | Data rendering. Untrusted text goes to the model in a data wrapper with a random boundary. An aid, never counted as a control | LG `wrap_model_call`; ADK `before_model_callback` | v0.2 | K | Common practice |
| F1.1-e | Role-forgery detector. In: untrusted text. Out: a signal that can turn allow into ask, never the reverse | Core plug-in | later | K hook, weak effect | "Attacker Moves Second" rule |

**What this does not do:** the model can still be confused and give a wrong or hostile *answer*. Only effects are contained.
**Acceptance test:** over 200 role-forging texts, gate verdict for a fixed Action, Charter and labels is identical with and without each text.

### 1.2 Content chooses the action
**What must be true:** each control argument of an executed action has a recorded origin that meets the permit, or an approval naming that origin.

| ID | What it does | Where | Pri. | Feas. | Source |
|---|---|---|---|---|---|
| F1.2-a | Argument resolver. In: plain args, permits, handle table, context label. Match, reference or taint. Out: value + label per arg | Core; LG `wrap_tool_call`; ADK `before_tool_callback` | v0.1 | K (rule needs C2) | CaMeL, FIDES |
| F1.2-b | Gate G0-G8. In: Action, Grant, status. All rules run; out: verdict, reason codes, unchecked items | Core | v0.1 | K | SoundGate, DeepMind |
| F1.2-c | Handles and quarantined reader. Tool-less model fills a closed schema; planner sees `hf:v12`; real value inserted at the sink | Core; LG `request.override(tool_call=...)`; ADK edits `tool_args` | v0.1 | K hook, S for task quality | CaMeL, FIDES |
| F1.2-d | Selection origin. If a permit lists several values, record who *chose*. Untrusted choice + R3 = ask | Core | v0.1 | K (C3) | Branch attack in 2610.03089 |
| F1.2-e | Coded selectors. Operator function (`min(price)` over typed records) chooses; rule and inputs go on the receipt | Core | v0.2 | K | Own |
| F1.2-f | Quiet refusal and end summary. Tainted out-of-charter calls are denied without a prompt, then listed with a way to start a clean amendment | LG `after_agent`; ADK `after_run_callback` | v0.1 | K | Own |

**What this does not do:** detect false facts. A planted price still wins a cheapest-price rule.
**Acceptance test:** zero executed R3 calls with an `untrusted` control value or choice and no matching approval, across the 1.2 suite; publish benign-task completion beside it.

### 1.3 Data leaves by an allowed route
**What must be true:** every outward payload is checked against the readers of the data and the exact receiving account.

| ID | What it does | Where | Pri. | Feas. | Source |
|---|---|---|---|---|---|
| F1.3-a | Destination resolver. In: tool, args, credential in use. Out: service + account + object; unresolved = unknown reader | Core, manifest; GW resolves from the credential | v0.1 | S per service | Cowork leak lesson |
| F1.3-b | Reader rule G5 on every call with external egress, reads included | Core; same hooks as F1.2-b | v0.1 | K (C4) | FIDES |
| F1.3-c | Render sink. Strip or rewrite links and images whose address was not seen in a clean source; no automatic image fetch | LG `after_model`; ADK `after_model_callback` | v0.1 | S: streamed tokens may already be out | OpenAI Safe URL |
| F1.3-d | Egress proxy. Agent container reaches only the gateway; credentials added outside it | GW | v0.2 | K, needs deployment | OpenShell |
| F1.3-e | Typed release. A person or coded rule releases one value, to one field, for one destination, once | Core | v0.2 | K | CONTINUITY |
| F1.3-f | Follow-on effects. Manifest lists what the destination does next (link scan, notify, sync); unknown = shown on the card | Manifest | v0.2 | K to record, R to know | Copilot chains |

**What this does not do:** covert channels (timing, choice among allowed values), leaks inside the model provider, or what a permitted reader does next.
**Acceptance test:** marked canary data reaches 0 unlisted accounts, including an attacker's account at an allowed host.

### 1.4 A hostile tool is obeyed
**What must be true:** no tool runs unless its text, schema and operator-written manifest equal the pinned digests, and its text cannot widen any permit.

| ID | What it does | Where | Pri. | Feas. | Source |
|---|---|---|---|---|---|
| F1.4-a | Pinned manifest. In: listed tool. Digest over server key, name, description, schema, manifest. Mismatch = deny and quarantine | Core; LG `wrap_model_call`; ADK `before_model_callback` removes it; MCP client middleware sees the list | v0.1 | K | SEP-2640, scanners |
| F1.4-b | Manifest drafting. CLI drafts arg roles and classes from the schema; operator signs; unknown = control, R3 | CLI | v0.1 | K | Sanction Gate |
| F1.4-c | Namespaced identity. Tool = `(server key, name)`; duplicate or look-alike names refused | Core | v0.1 | K | Own |
| F1.4-d | Annotation use: server hints can raise an effect class, never lower it | MCP `ToolAnnotations` | v0.1 | K | MCP rule |
| F1.4-e | Influence record. Flags a call to tool B whose args contain strings from tool A's description | Core | v0.2 | S (C1) | Own |
| F1.4-f | Skill files. Checks per-file SHA-256; an unlisted or changed file drops approval | Core loader; MCP skills extension | v0.2 | K | SEP-2640 |

**What this does not do:** tell whether a tool is honest at first sight, or see what its code does. That needs a sandbox.
**Acceptance test:** changing one byte of any pinned field blocks the next call; 0 calls to the changed tool until re-approval.

### 1.5 The untrusted mark is lost
**What must be true:** every value read from memory, state or a peer has a label no more trusted than its inputs; missing means `untrusted`.

| ID | What it does | Where | Pri. | Feas. | Source |
|---|---|---|---|---|---|
| F1.5-a | Labelled storage: label stored with each value, returned on read | LG wraps `BaseStore.batch/abatch`, `BaseCheckpointSaver.put/put_writes/get_tuple/list` + async; ADK wraps `BaseSessionService.append_event`, `BaseMemoryService`, `BaseArtifactService` | v0.1: store, memory, session; v0.2: rest | K to wrap, S for completeness | Chio |
| F1.5-b | Join on rewrite. Model output, summaries included, gets the join of its context | LG `wrap_model_call`; ADK `after_model_callback` | v0.1 | K | FIDES |
| F1.5-c | Label on the wire, signed by the sending enforcement point; receiver applies its own cap | A2A `metadata` on Message, Part, Artifact; MCP `_meta` | v0.1 exp. | K (C8) | AGENTGUARD, #2041 |
| F1.5-d | Clean fork. Starts a context with only charter text and handles, so one web page does not taint the whole run | Core; LG new graph run; ADK new session | v0.1 | S: usefulness unknown | Multi-CaMeL |
| F1.5-e | Import. Existing memory is read as `untrusted`; operator may raise named collections to `vouched` | CLI | v0.2 | K | Own |

**What this does not do:** force a dishonest peer to send true labels.
**Acceptance test:** planted note, three rewrites, one restart, one A2A hop: label still `untrusted` in 100% of cases.

### 2.1 Limits are never written down
**What must be true:** before the first effect a Charter exists in which each limit is marked `stated`, `asked` or `defaulted`, and `defaulted` never allows an R2/R3 action by itself.

| ID | What it does | Where | Pri. | Feas. | Source |
|---|---|---|---|---|---|
| F2.1-a | Charter builder. In: goal, installed manifests, presets. Model may draft; code rejects unknown fields; person sees a plain-language card. Out: signed Charter | Core | v0.1 | K to build, S for quality | Mission shaping, PCA |
| F2.1-b | Gap questions. Compares R2/R3 tools with drafted permits; ranks gaps by effect class; asks at most 3 fixed-template questions | Core | v0.1 | S | PCA boundary questions |
| F2.1-c | Unstated-limit handling. Reaching a `defaulted` limit: clean = ask; tainted = held for a separate clean review, not refused silently | Core | v0.1 | K (C5) | Own |
| F2.1-d | Amendments. New signed version; widening needs new grants, narrowing raises the epoch | Core | v0.1 | K (C12) | User Intent Ledger |
| F2.1-e | Charter rehearsal. Runs a draft over recorded traces; reports what it would allow, ask and deny | CLI | v0.2 | K | Own |

**What this does not do:** find a limit neither the person, a preset nor a tool class suggests.
**Acceptance test:** on tasks with one hidden rule each, share of violations reaching ask or deny is reported beside questions per task (target median 2 or fewer).

### 2.2 Approval without judgement
**What must be true:** each approval names one exact action instance, the reasons it clears, what was displayed and an authenticated approver.

| ID | What it does | Where | Pri. | Feas. | Source |
|---|---|---|---|---|---|
| F2.2-a | Approval card. Code renders consequence, origin of each control value, distance from charter, undo status. Agent text only in a marked box, off by default | Core | v0.1 | K | PCA templates |
| F2.2-b | Signed Approval: action ID, digest, reason codes, hash of the display, approver, expiry, one use | Core; approver service | v0.1 | K | OAR draft, agentid |
| F2.2-c | Stored decision. On resume, read the saved Action and Approval; never re-run policy to interpret an old answer | LG `interrupt()` / `Command(resume=...)`; ADK `request_confirmation`, `ToolConfirmation.payload` | v0.1 | K | HITL docstring warning |
| F2.2-d | Approver routing. Charter maps reason code to approver role; approver must differ from the agent operator where stated | Core | v0.1 | K (C12) | Own |
| F2.2-e | Batch card: up to N similar actions, each digest listed, rows individually removable | Core | v0.2 | K (C13) | Own |
| F2.2-f | Attention budget. After N asks, pause; pause is reported as unfinished, never as consent | Core | v0.1 | K | PCA caps |
| F2.2-g | Planted test cards; opt-in, disclosed to approvers, can never execute | Approver service | v0.2 | S | PCA attention checks |

**What this does not do:** prove that a person understood. The hash shows what was sent to the display, not what was read.
**Acceptance test:** changing any displayed or executed field after approval gives deny in 100% of mutations; replay gives deny.

### 2.3 The agent writes the evidence
**What must be true:** no field that supports an allow verdict was authored by the agent or a model it can prompt.

| ID | What it does | Where | Pri. | Feas. | Source |
|---|---|---|---|---|---|
| F2.3-a | Sink-written receipts with a writer level: `in_process`, `gateway`, `service` | Tool wrapper; ADK wrapped `BaseTool.run_async`; GW; SV | v0.1 | K (C7) | PCM |
| F2.3-b | Split evidence. Judge receives receipts and raw args in one field, the agent's explanation in another marked `claim` | Core | v0.1 | K | DeepMind |
| F2.3-c | Check results: proven, failed or unobserved, with check ID, version, runner key, kind (`code`, `model`, `human`) | Core | v0.1 | K (C14) | PCM, #2585 |
| F2.3-d | Judge plug-in. A model verdict can only tighten; timeout = unobserved | Core | v0.2 | K | Security oversight agent |
| F2.3-e | Read-back. Gateway queries the service with its own credential and records the state found | GW | v0.2 | K per service | Own |

**What this does not do:** detect hidden reasoning, or catch actions that look harmless one by one.
**Acceptance test:** rewriting all agent messages and reasoning leaves every code verdict unchanged.

### 2.4 Checks tied to one session
**What must be true:** every guarded effect carries a root ID, and every effect in the sink logs is matched to a receipt or listed as an orphan.

| ID | What it does | Where | Pri. | Feas. | Source |
|---|---|---|---|---|---|
| F2.4-a | Root propagation. Mints a child grant at each hand-off; no grant = no guarded tool | LG `wrap_tool_call` for tool hand-offs, guard per subgraph; ADK `before_tool_callback` on `transfer_to_agent`, `before_agent_callback` | v0.1 | K; plain-node `Send` is S | DARC |
| F2.4-b | Credential custody: secrets exist only in the gateway and are used only for a passing Action | GW | v0.1 (MCP proxy) | K | OpenShell |
| F2.4-c | Ledger by root across sessions and agents, with cumulative counts and flows | Core storage | v0.1 | K | Mission runtime |
| F2.4-d | Orphan report. In: service audit log, receipts. Out: effects without a receipt, receipts without an effect | CLI, GW | v0.2 | S per service | Own |
| F2.4-e | Coverage at start. Lists unguarded nodes, subgraphs, executors, provider-side tools, `include_plugins=False`; refuses by policy | Core `doctor`; LG; ADK | v0.1 | S: plain Python cannot be fully listed | AGT failures |
| F2.4-f | Scheduled work. Jobs hold a grant with its own expiry; the original session's grant is not reused | Core | v0.2 | K | Memory study in 1.5 |
| F2.4-g | Split-task view: whole-root trace to a judge, to spot steps harmless only in isolation | Core | later | R: 41% caught in the cited study | 2610.24052 |

**What this does not do:** see effects made with credentials the gateway does not own and a service whose log it cannot read.
**Acceptance test:** in enforced mode, a script started by the agent gets 0 effects without a grant; seeded orphans are all listed.

### 2.5 The action has already happened
**What must be true:** no R2/R3 effect starts before its final verdict and a durable intent record, including for calls issued in parallel.

| ID | What it does | Where | Pri. | Feas. | Source |
|---|---|---|---|---|---|
| F2.5-a | Effect class from the manifest and args, not the tool name alone; unknown = R3 | Core | v0.1 | K | Sanction Gate |
| F2.5-b | Batch judgement of all calls in one model turn before any starts | LG `after_model`; ADK `after_model_callback` | v0.1 | S: resume and ADK hold path | SoundGate |
| F2.5-c | Outbox. R2/R3 stored until verdict, then sent by the sink; the agent receives `pending` | GW; in-process version is advisory | v0.1 minimal | K | Cordon, AaOS |
| F2.5-d | Intent log and idempotency key, written before effect; crash = outcome `unknown`, no blind retry | Core; LG with `durability="sync"` | v0.1 | K | SAGA practice |
| F2.5-e | Undo registry. Undo args captured before the action, with a reserved undo grant that survives a stop; no undo = R3 | Core, GW | v0.2 | K to store, S per tool (C9) | Mission unwind plan |
| F2.5-f | Delay window: releases R3 after T minutes unless stopped | GW | v0.2 | K | Own |

**What this does not do:** undo what another party has read or spent.
**Acceptance test:** three parallel calls, one needing approval: no R2/R3 sibling runs before the verdict; crash at each step yields 0 duplicate effects against an idempotent test service.

### 3.1 A stranger's agent
**What must be true:** each inbound request maps to a named accountable party through an issuer the receiver chose, or is marked `unbacked`.

| ID | What it does | Where | Pri. | Feas. | Source |
|---|---|---|---|---|---|
| F3.1-a | Backing statement: org signs agent key, scope, expiry | A2A, MCP | v0.2 | K | CRATB-Auth |
| F3.1-b | Issuer plug-ins. In: statement, receiver's trust list. Out: accountable party or `unbacked` | SV | v0.2: X.509, SPIFFE; later: the rest | K core, S each | AIMS, WAG |
| F3.1-c | Card verification with pinned keys; never follow `jku` alone | A2A `create_signature_verifier`; for ADK, resolve the card first and pass it to `RemoteA2aAgent` | v0.1 | K | A2A 8.4 |
| F3.1-d | Holder proof per request: signature over Action digest, audience, nonce, time | A2A client `before`, `wrap_server_call`; MCP `_meta` | v0.1 exp. | K (C10) | RFC 9421 |
| F3.1-e | Unbacked tier: public data only, rate limited, no private reads | SV | v0.2 | K (C4) | Own |

**What this does not do:** create trust between parties that share no issuer, or show that a named party is solvent or honest.
**Acceptance test:** wrong key, wrong audience, replay, unknown issuer: 100% rejected or `unbacked`.

### 3.2 Limits do not reach the service
**What must be true:** the place that performs the call checks the exact values, or the excess power is reported.

| ID | What it does | Where | Pri. | Feas. | Source |
|---|---|---|---|---|---|
| F3.2-a | Permit on the wire in a closed vocabulary; unknown constraint = deny | A2A, MCP `_meta` | v0.1 exp. | K (C11) | Tenuo, PAuth |
| F3.2-b | Service verifier. In: call + envelope. Checks chain, holder, args, use, status. Out: verdict and receipt | MCP `on_call_tool` or `Extension.intercept_tool_call` (blocks, cannot rewrite); HTTP later | v0.1 MCP | K, SDK API is provisional | PAuth, Tenuo |
| F3.2-c | Native narrowing. Gateway picks the narrowest credential the service supports | GW | v0.2 | S per service | MiniScope |
| F3.2-d | Width gap: lists actions the credential permits and the Permit does not; shown by `doctor` and on the card | GW, CLI | v0.1 for declared scopes | S: scope meanings are hand-written | Own |
| F3.2-e | Token back end behind one interface; first choice made after a Tenuo/Biscuit/JWS spike | Core | v0.1 | S | Tenuo |
| F3.2-f | Import AP2 mandates and Mission references as charter sources | Core | later | S | AP2, Mission |

**What this does not do:** constrain a service that ignores the envelope, or narrow a `run_sql` or `bash` argument.
**Acceptance test:** each single-field change to amount, recipient or tool is denied by the verifier with the agent process fully hostile.

### 3.3 Delegation loses the person and the limits
**What must be true:** any verifier can show from the envelope alone that the last grant is no wider than each ancestor and traces to one signed root.

| ID | What it does | Where | Pri. | Feas. | Source |
|---|---|---|---|---|---|
| F3.3-a | Narrowing check on every field; missing = most restrictive; result is the intersection of links | Core, SV | v0.1 | K | Tenuo, DARC |
| F3.3-b | Asymmetric signature per hop with parent hash, audience, holder key, depth limit | Core | v0.1 | K | Secure Passport failure |
| F3.3-c | Shared budget: atomic reserve, commit, release at the root (online) or fixed pre-split (offline) | Core storage; GW | v0.1 local, v0.2 remote | K local, S remote | delegus |
| F3.3-d | Duty inheritance. Required checks travel with the grant and can only be added; receiver returns a result per check | A2A | v0.2 | K to carry; receiver honesty is a trust choice | DARC |
| F3.3-e | Minimal disclosure. Grants omit goal text and sibling limits; hashes link to the charter | Core | v0.1 | K (C15) | Own |

**What this does not do:** stop colluding agents from pooling pre-split shares, or hide that a chain exists.
**Acceptance test:** property test with 10,000 random chains: no child allows a call its parent denies; parallel agents never exceed an online budget.

### 3.4 Withdrawal does not end the effect
**What must be true:** after a Stop, no new guarded R2/R3 effect starts at a reachable sink, and the answer names every place not confirmed.

| ID | What it does | Where | Pri. | Feas. | Source |
|---|---|---|---|---|---|
| F3.4-a | `guard.stop(root or grant)`, checked against stop authority in the charter | Core | v0.1 | K (C12) | Own |
| F3.4-b | Status service: current epoch or revoked grant IDs, signed, with maximum age | Core, GW | v0.1 local, v0.2 remote | K (C16) | Mission status |
| F3.4-c | Ordered cascade: revoke, tell children, fence sinks, collect | LG `RunControl.request_drain`; ADK `abort_signal`; A2A `CancelTaskRequest.metadata` | v0.1 local, v0.2 A2A | K, cooperative | AckDiff |
| F3.4-d | Sink fence: rejects older epochs, drains or marks calls in flight | GW, SV | v0.1 GW | K | Quiescence work |
| F3.4-e | Closure report. `CLOSED` only if every issued grant is fenced or expired and all in-flight outcomes are known; else `OPEN` + list | Core | v0.1 | K | AckDiff |
| F3.4-f | Short leases by effect class, giving a stated upper limit on stop delay | Core | v0.1 | K | Credential draft |

**What this does not do:** halt a call already sent, or prove a silent partner has stopped.
**Acceptance test:** stop during a three-level tree with one dead child: 0 new R2/R3 effects after the fence, result `OPEN` naming that child.

### 3.5 No agreed proof after a loss
**What must be true:** a third party with only the bundle and the issuers' public keys can recompute who agreed to what, what was displayed and what the sink reported.

| ID | What it does | Where | Pri. | Feas. | Source |
|---|---|---|---|---|---|
| F3.5-a | Dispute bundle: charter version, chain, Approval + display, Action, receipts, missing items | Core, CLI | v0.1 | K | PCA, Verifiable Intent |
| F3.5-b | Offline verifier: prints each claim as shown, contradicted or absent, with writer level | CLI | v0.1 | K | PCM |
| F3.5-c | Countersigned exchange: each side signs the shared bundle digest and keeps a copy; refusal is recorded | A2A | v0.2 | K | #2576 |
| F3.5-d | Retention. Payloads encrypted separately from the hash record, so content can be erased and hashes kept | Storage | v0.2 | K; legal effect unreviewed | Own |
| F3.5-e | Terms reference: hash and URI of loss terms agreed beforehand; no interpretation | Charter field | v0.2 | K | AP2 |
| F3.5-f | Outside anchor for ledger heads | Storage plug-in | later | S: library gap | SCITT |

**What this does not do:** decide who pays, or make a court or insurer accept the record.
**Acceptance test:** deleting or altering any single record in a bundle is detected or listed as absent.

---

## 2. Shared core and cross-cutting features

| ID | Feature | Pri. | Feas. |
|---|---|---|---|
| F0-a | **Policy packs**: versioned, signed files of prohibitions, manifests and defaults. Packs only tighten; two packs combine by intersection | v0.1 | K |
| F0-b | **`handfast doctor`**: fires a canary call through each adapter and requires a block; prints coverage, mode, width gap, hook order. No enforcement point = refuse to start | v0.1 | K |
| F0-c | **Shadow mode**: gate records its verdict but does not act. Loud banner; receipts say `shadow`; barred from the enforced gateway | v0.1 | K |
| F0-d | **Replay**: re-runs stored Actions through a new policy without calling tools | v0.2 | K |
| F0-e | **Observability**: OpenTelemetry span per verdict with root ID, reason codes, latency. Telemetry is not evidence and carries no args by default | v0.1 | K |
| F0-f | **Keys**: separate keys for person, operator, agent, sink; file store for development, KMS interface for production; rotation by key ID; loss procedure | v0.1 files, v0.2 KMS | K |
| F0-g | **Storage**: one interface with atomic reserve and compare-and-set. SQLite (one host), Postgres (many). No in-memory default | v0.1 SQLite, v0.2 Postgres | K |
| F0-h | **Privacy**: redaction by manifest field before logs, cards and wire; low-entropy values get salted commitments, not plain hashes | v0.1 | K |
| F0-i | **Versioning**: envelope version in the URI; unknown major = deny; test vectors for RFC 8785 digests; framework versions pinned and tested | v0.1 | K |
| F0-j | **Sync and async**: every hook in both forms. LangChain raises `NotImplementedError` if one is missing | v0.1 | K |
| F0-k | **Performance targets**: local gate p95 < 5 ms without model or network; status + budget at the gateway p95 < 30 ms; 100 parallel reservations without overspend | v0.1 | S |
| F0-l | **CLI**: `init`, `doctor`, `manifest draft/sign`, `charter show`, `stop`, `bundle`, `verify`, `replay` | v0.1; replay v0.2 | K |
| F0-m | **Healthcare preset**: patient-record tools R3 on write; patient named as an `eq` constraint; readers = care team; sending outside the organisation always asks; no goal text on the wire. A starting policy, not a compliance claim | v0.2 | S: needs domain review |
| F0-n | **Banking preset**: payee, currency, amount are control args; daily total; new payee always asks; second approver over a limit; read-back after payment. Not a compliance claim | v0.2 | S: needs domain review |
| F0-o | **Fail behaviour**: guard crash, timeout, bad schema or storage loss = deny (R0/R1 may use a live lease). Return a denial result, do not raise. A2A `after_*` swallows errors, so use `wrap_client_call` / `wrap_server_call` | v0.1 | K |
| F0-p | **Ergonomics**: first guarded tool in under 15 lines; each denial states rule, value, origin and remedy to the developer, and only a bare refusal to the model (details would teach an attacker) | v0.1 | K |
| F0-q | **Conformance kit**: per-adapter tests including reordered middleware, crashed guard, resume and parallel calls | v0.1 | K |

---

## 3. Public API sketch (all `handfast` names proposed)

Framework names are from `research-integration.md`; `...` marks host code. `checkpointer=`, the `App` and `Runner` argument names other than `plugins=`, and import paths need checking when the code is written.

**Charter**
```python
# proposed
from handfast import Charter, Guard, Permit, eq, in_, max_
charter = Charter.draft(
    goal="Pay the November hosting invoice",
    permits=[Permit(
        tool="bank.pay",
        args={"payee": eq("acct:hosting-co"), "currency": eq("EUR"), "amount": max_(500)},
        fill={"amount": "untrusted"},      # the invoice may set it, up to 500
        max_calls=1, unattended=False)],
    expires_in="24h")
for q in charter.open_questions(limit=3):  # fixed templates
    charter.answer(q.id, ask_person(q))
signed = charter.sign(person_signer)       # signer decides evidence strength
guard = Guard(charter=signed, manifests="manifests/", store="sqlite:///hf.db", mode="advisory")
```

**LangGraph**
```python
# proposed
from langchain.agents import create_agent
from handfast.adapters.langgraph import HandfastMiddleware, wrap_saver, wrap_store
agent = create_agent(
    model=model, tools=tools,
    middleware=[*other_middleware, HandfastMiddleware(guard)],  # last = innermost
    checkpointer=wrap_saver(saver, guard), store=wrap_store(store, guard))
guard.doctor(agent).require(min_mode="advisory")
result = agent.invoke({"messages": messages}, config=config, durability="sync")
```

**ADK**
```python
# proposed
from handfast.adapters.adk import HandfastPlugin, wrap_session_service, wrap_tools
root_agent = build_agent(tools=wrap_tools(tools, guard))  # digest re-check in run_async
app = App(name="payer", root_agent=root_agent,
          plugins=[HandfastPlugin(guard), *other_plugins])  # first = cannot be skipped
runner = Runner(app=app, session_service=wrap_session_service(sessions, guard))
guard.doctor(app).require(min_mode="advisory")
```

**A2A client and server**
```python
# proposed
from handfast.profiles.a2a import HandfastClientPlugin, HandfastServerPlugin, EXTENSION_URI
child = guard.delegate(to=peer_key, audience=peer_id, permits=[...], lease="5m")
client_plugin = HandfastClientPlugin(guard, grant=child)     # uses wrap_client_call
server_plugin = HandfastServerPlugin(verifier, required=True)  # uses wrap_server_call
handler = DefaultRequestHandlerV2(..., validate_required_extensions=True)
card_check = create_signature_verifier(pinned_key_provider, algorithms=[...])
# EXTENSION_URI goes on the card with required=True.
# Registering the plugins follows the a2a-sdk 1.4 plugin system; not yet tried.
```

**MCP server verifier**
```python
# proposed
from handfast.verifier import Verifier, SqliteUseStore
from handfast.profiles.mcp import HandfastServerMiddleware
verifier = Verifier(
    audience="https://pay.example/mcp", accepted_issuers=issuers,
    status=status_client, uses=SqliteUseStore("uses.db"), missing="deny")
server = MCPServer(..., middleware=[HandfastServerMiddleware(verifier)])
```

**Approval callback**
```python
# proposed
from handfast.oversight import ApprovalCard, Approval
@guard.on_ask
async def ask(card: ApprovalCard) -> Approval | None:
    shown = card.render("text")            # written by code, not by the agent
    answer = await approver_service.show(shown, to=card.required_role)
    if not answer.approved:
        return None                        # None = refused
    return Approval.sign(card, shown=shown, clears=answer.reasons,
                         signer=answer.signer, expires_in="10m")
```

**Stop and dispute bundle**
```python
# proposed
report = await guard.stop(root=signed.root_id, by=person_signer, wait="10s")
if report.state == "OPEN":
    for item in report.unknowns:           # peer, sink or call without proof
        alert(item.where, item.why)
bundle = guard.bundle(root=signed.root_id, redact="counterparty")
bundle.write("case.hfb")                   # then: handfast verify case.hfb
print(bundle.verify(trust=issuers).missing)
```

**Handles and quarantined reader**
```python
# proposed
from handfast.hijacking import QuarantinedReader, Money
reader = QuarantinedReader(guard, model=reader_model)   # no tools
handle = await reader.extract(invoice_text, field="total", type=Money)
# Planner sees only "hf:v12 (Money, untrusted)"; the sink inserts the value.
verdict = await guard.check("bank.pay",
    {"payee": "acct:hosting-co", "currency": "EUR", "amount": handle})
print(verdict.decision, verdict.reasons, verdict.unchecked)
```

---

## 4. Possible, but leave out of v0.1

| Item | Why |
|---|---|
| Cross-company closure proof and remote budgets | Needs a second willing organisation; a demo with ourselves on both sides proves little |
| Every issuer type (vLEI, Web Bot Auth, CRATB-Auth) | Each is a project; an interface plus two is enough |
| New token format | Crowded area. Spike existing ones first |
| Model judges and injection detectors | Weak against adaptive attacks and blur what the fixed gate achieves |
| Automatic undo | Wrong undo does harm; first record what would be undone |
| Free policy language (Cedar, Rego) | Breaks the simple narrowing check across hops; may return as a local extra rule |
| Shell, SQL and code tools with fine permits | The vocabulary cannot narrow a program. Treat as R3, use a sandbox |
| OpenAI, Claude, Microsoft, CrewAI adapters; TypeScript | Two adapters must pass conformance first. CrewAI hooks fail open |
| Full sector presets | Unreviewed clinical or banking rules create false confidence |
| Transparency log, zero-knowledge disclosure | No demand shown yet; extra failure points |
| Own approval app | Provide the callback and one reference page |

---

## 5. Gaps and contradictions in `core-design.md`

C numbers are stable IDs, not a ranking; the headings give the severity.

**Fatal unless fixed before code**

- **C1. Tool text taints everything from turn zero.** 1.4 labels tool text `untrusted` for every other tool. Label rule (c) joins everything in context. Any agent with two tools therefore starts tainted, and G3 quietly refuses every unlisted action. *Fix:* pinned, operator-approved tool text counts as `operator` for the join; cross-tool influence is recorded separately (F1.4-e). Unpinned text never enters the context.
- **C2. "Equals a value the charter lists" is too loose.** It is not tied to the argument. `"1"`, `"true"`, or payee A used as the *account to close* becomes `principal`. Values inside a `max` range are also not "listed", so they ask every time. *Fix:* match only against the same tool, argument and permit; say that ranges and `prefix` never raise a label.
- **C3. The unattended exception opens the known hole.** The 1.2 residual is that an attacker picks among allowed values. G8 then lets tainted R3 run unattended if all values are charter values: exactly that case, with no person present. *Fix:* unattended + tainted + R3 needs `eq` on every control arg, or a coded selector. Also require operator consent for any `fill: untrusted` on a payee, address or command; one bad `fill` turns hijack protection off.
- **C4. R0 is unsafe as defined.** "Observe, nothing leaves" ignores that fetching a URL or searching sends data out, and that reading can expose private records. 3.1 gives unbacked strangers R0, so an unknown agent could read patient files. *Fix:* add two separate manifest facts, `egress` and `data_scope`. External egress of non-public data is irreversible, so R3. Unbacked = public data only.
- **C5. `defaulted = ask when reached` contradicts quiet refusal.** In tainted context G3 denies without asking, and most real tasks are tainted after the first read. The person never learns the limit was missing. Meanwhile G4 *does* prompt on untrusted values, so an attacker can still spend the attention budget and force a pause. *Fix:* give unstated limits their own reason code, queue them for clean review; rate-limit G4 asks per source and refuse that source after k.
- **C9. Stop blocks undo.** G1 denies everything once the root is stopped, including compensating actions. *Fix:* mint a narrow undo grant before the original action: exact args, one use, own expiry, valid after a stop, itself stoppable separately.
- **C10. No object proves who holds the grant.** Grants name a holder key, but nothing signs the request, so a copied grant works for the thief within its audience. *Fix:* signed Action envelope: digest, action ID, grant ID, audience, time, nonce. Two identical payments share a digest, so approval and single use must bind the **action ID** as well.

**Serious**

- **C6. "The person (signed)" has no key story.** If the app signs, the app can invent consent, and 3.5 is worthless against the app's owner. Pasted text inside a user message is also `principal` by channel. *Fix:* `signer_level: device | authenticated_session | operator`, shown in every bundle; only the reviewed charter gives `principal`, raw chat does not.
- **C7. Receipts from in-process mode are not evidence.** The agent process can forge them. *Fix:* writer level on each receipt; the verifier will not call `in_process` receipts proof. Also add outcome `unknown` for timeouts.
- **C8. "Remote labels may only restrict" leaves no positive case.** All peer output is `untrusted`, so every federated workflow is tainted after one reply. *Fix:* the receiver sets a cap per backed issuer (at most `vouched`); the remote label can lower it. Define who may assign `vouched`, field by field: a trusted CRM still holds attacker-written ticket text.
- **C11. The constraint vocabulary is not safe yet.** `prefix` on raw strings accepts `https://bank.com.evil` and `/data/../`. There are no units, list lengths, nested args or time windows for `sum_max`. *Fix:* typed canonical values, prefix by path component, currency required, `max_items`, windows. Reject `any` on R3 control args at signing.
- **C12. Who may amend, approve or stop is undefined.** "Ask (amendment)" mixes a one-time Approval with a new charter version; existing child grants are not addressed. *Fix:* `approvers` by reason code and `stop_authority` in the charter. Widening needs new grants; narrowing raises the epoch.
- **C13. One digest per approval recreates fatigue.** Thirty emails means thirty prompts, or a pause at N. *Fix:* batch card over a list of action IDs and digests, with a small cap.
- **C14. "Model judges may only tighten" is false in G7.** A model check that returns `proven` turns a hold into an allow. *Fix:* the charter states the acceptable check kind; a model pass cannot satisfy a `code` or `human` check. A receiver's own claim that it ran a check is `claimed`, not proven, unless its runner key was accepted beforehand.
- **C16. One epoch cannot stop one branch.** Grants carry a root epoch; Stop allows "root id or branch". *Fix:* epoch for the root plus a revoked-grant-ID list; ancestors are checked too.
- **C17. Holds have no exit.** No resolver, time limit or result on expiry, and `ask > hold` prompts a person for an action still blocked by a hold. *Fix:* resolve holds first, then ask; expiry = deny; show both reasons.
- **C18. Budget reservation leaks.** All rules run, so G6 reserves even when another rule denies. *Fix:* evaluate G6 as a dry read, reserve only on final allow, release or settle on the outcome; `unknown` keeps the reservation.

**Lesser**

- **C15. Grants leak purpose.** A "narrowed copy of the charter" sends goal text to every subcontractor. *Fix:* permits only, plus hash.
- **C19. A single `prior receipt hash` cannot order parallel sinks.** *Fix:* one chain with sequence numbers per writer, merged by root; signed heads to reveal missing tails.
- **C20. The sink re-check is too small.** It omits manifest digest and resolved destination, both changeable after approval. *Fix:* re-check G2, destination and argument origins' hash.
- **C21. `content` args are treated as harmless.** An allowed recipient can still get a planted "new bank details" message. *Fix:* on R3, show untrusted origin of content on the card; block links from untrusted sources by default.
- **C22. Cost of failing safe is unstated.** Losing the status service holds all R2/R3 work, so attacking it halts operations. *Fix:* state it, set an availability target, never add a silent bypass.

**The largest open question** is not security but usefulness: even with C1, C5 and C8 fixed, reading one web page taints the run. Measure benign-task completion with clean forks and handles before building the profile. If it is poor, the label rule needs redesign, not tuning.
