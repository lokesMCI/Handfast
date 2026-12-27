# Critique of Handfast core design v1

27 Dec 2026. Reviewed: v0, v1, prior art, integration research, evaluation sections 3, 4 and 6, features sections 4 and 5. Counterexamples are reasoned from the text of the rules; I did not run them. Rival sources were read, not executed.

**Severity.** BLOCKER = a central promise is false as written; fix before freezing the spec. MAJOR = an ordinary user or attacker will hit it. MINOR = fix during the build.

## 1. Verdict

The gate is a sensible containment design, mostly honest about its limits. Four things break it today: the clean fork launders choices, approvals bind names and not contents, a person's yes turns attacker text into trusted text, and the A2A profile checks tool names that the other side does not share. The best novelty claim (origin lowers authority at the receiving organisation) already exists as code. **Do not build the protocol now. Build the breakage suite and a thin runtime, and reuse someone else's token.**

## 2. The rules

### Blockers

**K-01. The clean fork launders the attacker's choice.**
The charter allows paying invoices A, B or C. Text in an email says "only C is urgent". The tainted planner starts a "clean" context with handle C. Every value is now allowed, the context counts as clean, and G8 lets an `unattended` payment through. If the fork also carries a summary or task sentence written by the planner, everything is laundered. v1 says "charter plus handles" but not who picks the handles, when, or how often.
*Fix:* fixed code chooses the fork point and the handle set from a charter step, before untrusted text is read. The only text in a fork is charter text. A fork requested by a model carries `selection_tainted`, and G3, G5, G6 and G8 treat it as tainted. The same applies to parallel workers and handoffs.

**K-02. The digest binds a pointer, not the thing.**
A person approves `deploy(ref="main")` at 10:00. The branch changes at 10:05. The sink finds the same digest and deploys other code. The same works for `pay(invoice_id=7)`. The sink rechecks G1, G2, digest, destination and single use, but not contents, and not G5, G6 or G7, so tests that passed on the old commit still count.
*Fix:* the manifest marks reference arguments. The gate resolves each to an immutable version or hash, shows it, puts it in the digest and rechecks it at the sink. Give check results an age limit and bind them to the same version. If a reference cannot be pinned, the card says "may change" and unattended use is refused.

**K-03. Signing launders.**
Parked items wait for a "clean review" where the person can amend the charter. An attacker parks "add supplier X, account Y". A tired person accepts. Account Y is now a charter constant, so it is `principal`, passes G4 for good and can satisfy `unattended`. Charter drafting has the same hole if a model fills permits from a pasted email.
*Fix:* a signature gives consent, not origin. Keep the original source on every charter value. Accepting a parked item gives one exception for one action. A standing permit needs a separate act, with the value taken from an independent source. Values that came from untrusted text never satisfy `unattended`.

**K-04. Permits do not mean anything across A2A.**
G3 needs "a permit covers tool and args in every link". A2A agents are opaque and exchange messages. The buyer's permit says `bank.pay(payee, amount)`; the travel agent's real call is `gds.issue_ticket(pnr, form_of_payment)`. Nobody has defined which permit covers it. If the receiver supplies the mapping, the receiver decides what the person agreed to.
*Fix:* limit the profile to MCP, where the caller sees a schema, plus a very small shared vocabulary of commitments (`pay`, `disclose`, `book`) with typed fields. For all other A2A work, carry only identity, expiry, spending ceiling and duties, and report scope as `unobserved`.

### Majors

**K-05. Text the hooks never saw counts as clean.** Missing labels are untrusted, but unseen reads have no label to miss. A LangGraph node fetches a page itself and puts it in state; the next model call contains it; the gate believes the context is clean. Such nodes have no tool hook. *Fix:* at every model call, compare each message with a register of labelled content. No entry = `untrusted`. If the model call itself cannot be seen, the run is never clean.

**K-06. Results have no label rule.** A trusted CRM returns an attacker's ticket text in one field and the real customer address in another. The gate cannot label them without a rule per output field. *Fix:* add `output_labels` to the manifest. Default: `untrusted`, readers = the store's owner.

**K-07. Everything rests on manifests being right.** One operator writes role, effect class, exit, undo, reference and output facts for every tool. Example: `note` is marked as content but the bank reads it as an instruction. A wrong manifest silently removes G4 to G8. *Fix:* ship about ten reviewed manifests, refuse R2/R3 tools without one, and test each manifest in a sandbox (does undo restore the state, what traffic leaves). State this as the largest trust assumption.

**K-08. A reversible write can be an irreversible leak.** A commit to a public repository is R1, "undoable". If `egress` is false, G5 never runs. Revert does not unread a secret. *Fix:* any write to a place with more readers than the data allows is egress and R3 for confidentiality. `egress` defaults to true.

**K-09. Allowed arguments are a channel.** An amount up to 500.00 in cents has 50,001 values, about 15.6 bits per call. Times, file names, the order of calls and refusals carry more. Free text carries everything. *Fix:* apply G5 to the whole call, as v1 intends, and also to R0/R1 calls that outsiders can observe. Accept and state the remaining channel. Never claim "cannot leak".

**K-10. Lists allow wrong combinations.** `payee in {A,B}`, `amount in {100,5000}` permits B + 5000, though the person meant A + 5000. *Fix:* allow rows of values that belong together. Require rows for R3 lists.

**K-11. The shell rule rewards removing bans.** Opaque tools "never run unattended while any prohibition exists". An operator who wants an unattended shell deletes the prohibitions, or never writes one. *Fix:* the condition is isolation, not bans: opaque tools run in a sandbox without credentials or free network access, or they are never unattended.

**K-12. `unattended` becomes the default in practice.** R3 asks each time; one flag stops that. "Clean" shows only that no known untrusted text was read. A confused model can still spend up to a `max`. *Fix:* unattended R3 always needs exact values or rows, a count, a total and an expiry. `doctor` reports the share of effects that nobody saw.

**K-13. Limits per task do not limit an attacker who creates tasks.** If each incoming email starts a root, 100 emails give 100 × 500. Attention limits fail the same way. *Fix:* standing budgets per person, account and trigger, above the root. Unlinked roots by different people: accept and state.

**K-14. The attention budget can be spent by others.** "k per source" does not define a source. Ten sender addresses give ten allowances, enough to pause the task; the expired hold then becomes a deny. *Fix:* all unauthenticated senders share one bucket. Reserve questions for steps the charter lists. Cap and merge parked items and show counts by source.

**K-15. Batch cards hide the odd one out.** Nineteen normal invoices and one with a changed account sit in a tidy list with one button. *Fix:* same tool and same permit only; items with an untrusted control value are not batchable; show total, largest item and differences from last time.

**K-16. Handles can be swapped.** A page tells the planner to use `hf:v13` instead of `hf:v12`. Both labels are valid. A handle can also be placed in a free-text argument, so the sink prints a private value to an outsider. *Fix:* random handles, bound to root, source field and intended argument. Wrong slot = deny. Apply readers after the value is inserted.

**K-17. The holder signs something it cannot see.** The planner holds only a handle, yet the Action needs exact args and the holder's signature. Either the planner sees the value (losing the quarantine) or the gateway changes a signed object. *Fix:* two digests. The holder signs the request with handles; the gateway signs the resolved effect and links both. Approval binds the second.

**K-18. Undo grants survive a stop, in whose hands?** If the agent holds them, a hijacked agent can cancel forty real bookings after being stopped. *Fix:* the gateway holds them; only someone with stop authority can use them, from a list. An undo with its own cost needs approval.

**K-19. Ordinary work still drowns in questions.** Default `fill` for R2/R3 is `operator`. A customer address from the CRM is at best `vouched`, so every support reply asks. Two clients' documents in one context leave no common reader, so nothing can be sent. *Fix:* a coded relation such as `recipient = sender of ticket T`, and one context per client.

### Minors

- **K-20.** Undefined: source, context (after compaction?), clean review, coded selector, "fresh enough", who grants `vouched`. *Fix:* a glossary with a test for each term.
- **K-21.** Defaults must be filled before the digest and shown as filled. State it in G0.
- **K-22.** The "again?" question misses a duplicate that differs by one cent. *Fix:* a business key per tool, such as payee + invoice number.
- **K-23.** Timeouts keep their reservation and can freeze a budget. Accept and state; the operator settles by hand.
- **K-24.** A server that keeps changing its description quarantines itself: safe, but an outage. Accept and state.

## 3. The protocol

**K-25 MAJOR. Stripping is a free downgrade.** An intermediary deletes the extension from the card and the metadata from the message. The a2a-sdk does not enforce `required` unless a switch is set, the card signature check is only a SHOULD, and ADK's `RemoteA2aAgent` fetches cards without a verifier. "Missing means untrusted" still allows R0/R1. *Fix:* pin per peer "this peer must speak profile version X", outside the card. Missing data from such a peer = refuse. Sign the version inside the envelope. For unknown peers, public data only.

**K-26 MAJOR. Some A2A calls cannot carry the envelope.** `GetTask`, `ListTasks` and `SubscribeToTask` have no request metadata, yet they return results. Only transport login protects them. Handfast's `hold` and `park` also have no task state, and extensions may not add one. *Fix:* signed headers for those calls (RFC 9421), a fixed mapping to `INPUT_REQUIRED` or `AUTH_REQUIRED`, and a check before the first streamed artifact.

**K-27 MAJOR. Replay protection needs shared, durable memory.** A nonce kept in one process does not stop a replay to a second copy, or after a restart. *Fix:* one atomic durable store per audience; keep nonces for validity plus twice the allowed clock skew; refuse to start R2/R3 without it.

**K-28 MAJOR. "Status fresh enough" is a promise about somebody else's clock.** A five-minute lease plus two minutes of skew gives seven minutes of life after a stop. A holder can withhold bad news by presenting older signed status. *Fix:* publish the bound as status age + skew + time in flight. For R3, the sink asks online or with a challenge. Blocking the status service halts R2/R3: accept and state.

**K-29 MAJOR. Cross-company labels, checks and `CLOSED` are claims.** Company B signs "legal reviewed this" or "all stopped". The signature shows who said it. *Fix:* `CLOSED` only covers sinks we control or whose keys were accepted in advance; otherwise `ATTESTED BY B`. Same wording for remote checks.

**K-30 MAJOR. The operator can forge the user.** With `authenticated_session` or `operator` signing, the firm that runs the agent can make the consent it later presents. *Fix:* call this evidence between the firm and others, never evidence against the firm. For disputes with the user, require a device signature. Specify key rotation, compromise date and backup; v1 has none.

**K-31 MAJOR. The envelope leaks.** One root id across vendors links them. Status polling shows when each partner acts. Unsalted digests of small values (an amount, a diagnosis code) can be guessed. *Fix:* a different id per audience, short signed status attached by the holder where the class allows, salted commitments, no goal text.

**K-32 MINOR. Canonical JSON has traps.** RFC 8785 uses double-precision numbers: 9007199254740993 and 9007199254740992 become the same value, so two account numbers can share a digest. It does not normalise Unicode either. *Fix:* ids and money as strings, currency required, duplicate keys refused, suspicious characters marked on the card, published test vectors.

**K-33 MINOR. Cost attacks.** Long chains, large batches and floods of refused calls use CPU and storage. *Fix:* limits on depth, size and rate before any signature is checked.

**What the base protocols permit.** A2A extensions may add metadata and headers, not fields or states. MCP is stateless, so authority travels with every request; its Python hooks are provisional. Cancellation is best effort in both.

## 4. Status of the 15 problems

Assumes the fixes above. "Contained" = limited harm, not absence. Federated = the promise at the *other* organisation.

| Problem | Advisory | Enforced | Federated | Why; is v1's claim honest? |
|---|---|---|---|---|
| 1.1 Text passes for the user | contained | contained | contained | Role gives no power; lies to readers remain. Honest |
| 1.2 Content chooses the action | contained | contained | contained | Allowed choices can still be steered. Too strong until K-01 and K-03 are fixed |
| 1.3 Data leaves | contained | contained | evidenced | After release we have only the partner's promise. Honest, except K-08 |
| 1.4 Hostile tool | detected | contained | not solved | Pins show changed text, not changed behaviour; remote tools are invisible. Mostly honest |
| 1.5 Mark is lost | contained | contained | contained | Falls back to untrusted; a peer's reader limits cannot be enforced. Needs K-05 |
| 2.1 Unwritten limits | contained | contained | not solved | Defaults ask, but only about foreseen effects; tool names do not travel (K-04) |
| 2.2 Empty approval | not solved | evidenced | evidenced | We can show what was displayed, not that it was understood. Honest |
| 2.3 Agent writes the evidence | not solved | contained | evidenced | In-process records can be forged; remote checks are claims. Needs saying |
| 2.4 Checks tied to a session | detected | contained | evidenced | Only for credentials that were actually moved. Honest |
| 2.5 Already happened | contained | contained | evidenced | Holding works before release, never after. Honest |
| 3.1 Stranger's agent | not solved | contained | contained | Needs a shared issuer; identity is not honesty. Honest |
| 3.2 Limits miss the service | contained | prevented | contained | Prevented only for typed calls through our gateway |
| 3.3 Delegation loses limits | contained | prevented | contained | Prevents wider grants, not bad use of allowed ones |
| 3.4 Withdrawal | contained | contained | evidenced | Stops the next call, not the current one. `CLOSED` is too strong (K-29) |
| 3.5 Proof after a loss | not solved | evidenced | evidenced | Between firms yes; against the operator only with device keys (K-30) |

Two of 45 cells are "prevented". The README should show this table and say "addresses", never "solves".

## 5. Novelty

### What I opened

**Proof-Carrying Authority** (GitHub `Atlas-Authorization/pca`; created 11 Oct 2026, MIT, 0 stars, unaudited).
- `packages/pca/src/param-provenance.ts`, "rule 17": the receiving verifier classifies the origin of each important parameter itself. The agent can only make a label worse. A tainted critical value triggers a typed question or a denial. Signed label receipts from another site count as `tool`, not as first-party.
- `taint.ts`: anything the server cannot vouch for counts as worst case, and this raises the approval threshold.
- `pca-intent/src/provenance.ts`: the card carries a fixed banner such as "This value was suggested by content on the page, not by you."
- `pca-evidence`: dispute bundle with grants, rendered-card digests, effects and revocation epochs, and an explicit `unverified` result.
- *Gaps:* the list of inputs is declared by the agent; its own notes call under-declaration a known boundary. Dataflow is only as good as its tagging. Revocation distribution is left to the user. The A2A package is experimental, and I found no mention of taint or provenance in its source, so the join over A2A is possible but not shown.

**Chio** (`backbay-labs/chio`; `spec/PROTOCOL.md`, `chio-runtime-core/src/treaty.rs`, IETF draft of 12 Dec 2026).
- Treaties intersect both sides' action classes, take the stricter mode, and reject when required evidence is missing or unverified. Evidence is `verified`, `observed`, `asserted`, `unverifiable` or `rejected`.
- Taint follows a principal and lineage beyond a session; unknown history is worst case. Approvals bind exact intent.
- *Gaps:* I found no influence label passed between kernels in these texts. The draft says a local stop cannot guarantee that a remote kernel has stopped.
- *Correction to the prior-art file:* Chio does list a LangGraph package (`chio-langgraph`, on PyPI at 0.1.0).

**New rival, missing from the prior-art file:** `draft-das-distributed-agent-authority-finality-00` (22 Oct 2026), read in part. It describes conservative influence lineage between agents (output inherits the restrictions of all inputs; origin as data, not authority), a "convergence barrier" that refuses to declare a stop complete while a connector or worker is unresolved, observation-coverage attestation and human reconstruction of transactions. I saw no running code. **The author states that patent applications cover related material.** That is not a legal finding; get advice before shipping closure and coverage features commercially.

Mission-Bound was not opened.

### What survives

| Claim | Verdict |
|---|---|
| All 15 in one SDK | Dead as novelty |
| Origin lowers authority at the receiver | **Dead as an idea** (PCA rule 17). Left: labels set by a gateway instead of declared by the agent, shown working over A2A |
| Travelling duty with evidence and declared gaps | Mostly dead (Chio treaties, DARC, Das). Left: a small A2A mapping |
| Hold by reversibility; approval bound to display | Dead |
| Closure across organisations | Idea dead (AckDiff, Das). Left: two independent implementations passing the same test |
| Public suite comparing products on live models | **Best survivor**, moderate confidence. PCA control-evals, AMEP and AGT tests exist; I did not find a neutral comparison over these 15 |

"Not found" is not proof of absence. No patent search was done.

## 6. Recommendation

**Do something narrower, and contribute the rest.**
1. Build the breakage suite as its own project, with adapters for a plain agent, host approval features, PCA, Chio and Tenuo.
2. Build a small Python runtime for LangGraph, then ADK: labels set outside the agent, pinned approvals, one gateway.
3. Put the token behind an interface. Try Tenuo and PCA first. Write no new token.
4. Take the A2A part to proposals #2041 and #2585. Start a separate profile only if two organisations outside this project want to test it.

**Strongest counter-argument.** The rivals are weak foundations. PCA is under three months old, has no visible users and spreads over more than 80 packages. Chio is a research preview. A small Python kernel that one reviewer can check could win on trust, and waiting for others may mean the join never ships. That is why the runtime stays in the plan. It does not justify a new wire format before anyone has shown that agents still work under these rules.

## 7. Adoption and the cheapest test

**Who would install it:** teams already running agents that pay, send mail or change production, with a security reviewer blocking release. Not hobby projects, read-only assistants or coding agents that mainly need a sandbox.

**First day:** writing manifests, wrapping saver and store, moving credentials to a gateway, choosing approvers, then too many questions. Many will stop at advisory mode, the weakest, and believe they are safe.

**What kills it (K-34, MAJOR):** needless questions; host frameworks adding "good enough" approvals (LangChain already has approval and automatic-mode middleware); manifest upkeep; one public bypass after a loud claim. *Fix:* run the test below before the build.

**Cheapest experiment.** No signatures, no protocol, no gateway. Put G2 to G9, handles and the code-chosen fork into a LangGraph wrapper with a mock tool set. Use 100 honest tasks (support mail, purchasing, code changes, calendar) and 100 attacks, three runs each, same model, against two baselines: no guard, and *simple controls* (tool allowlist, spending cap, approval for every irreversible call). Hold back a third of the tasks from tuning.

**Stop if any one is true:**
- honest task completion falls **more than 10 percentage points** below no guard;
- **more than 1 unwanted question per honest task** on average (v1's predecessor asked 15 where 7 were wanted, in 20 cases);
- successful attacks are not **at least 50% fewer** than with *simple controls*.

These thresholds are my judgement, not from literature. Fix them before the run. If the uncertainty range crosses a line, add tasks; do not argue. The third line matters most: beating an unguarded agent proves little.

**Demand check:** ask ten matching teams to write manifests for two of their own tools. Fewer than three finish = stop the SDK and keep only the suite.

## 8. What the first release must cut

**Keep:** LangGraph adapter; ten manifests; G0 to G9 with the fixes above; handles; one fork type; approval card; local stop and receipts; one reference gateway for two or three tools; `doctor`; the suite.

**Cut (K-35, MAJOR):** the A2A profile and every cross-company promise; closure proof beyond our sinks; remote budgets; issuer plug-ins; a new token; dispute bundles as a selling point; memory for arbitrary stores; automatic undo; model judges; planted test cards; `vouched` from remote peers; unattended opaque tools. ADK follows once LangGraph passes.

Document all 15 problems, but mark each *tested now*, *designed* or *not solved*.

**Order:** fix K-01, 02, 03, 05, 06, 08, 11 and 17 on paper; run the experiment; then K-07, K-18 and K-30. K-04 and the rest of section 3 wait for a second organisation.

## 9. Primary sources

- PCA: `https://github.com/Atlas-Authorization/pca` (README; `packages/pca/src/taint.ts`, `param-provenance.ts`; READMEs of pca-a2a, pca-dataflow, pca-evidence, pca-revoke; `pca-intent/src/provenance.ts`; `docs/security/threat-model.md`)
- Chio: `https://github.com/backbay-labs/chio` (`spec/PROTOCOL.md`; `docs/start-here/OVERVIEW.md`; `docs/security/active-defense-rollout.md`; `treaty.rs`); `https://www.chio.computer/docs/reference/ietf-draft`; `https://www.chio.computer/whitepaper`
- Das: `https://www.ietf.org/ietf-ftp/internet-drafts/draft-das-distributed-agent-authority-finality-00.html` (sections 1, 7.2, 7.6, 7.9, 7.11 in part)
