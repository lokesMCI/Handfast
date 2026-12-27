# 6. Authorization

`handfast.authorization`: who the agent is, whom it acts for and what it may do cannot be shown.

*Prevented* = blocked by a fixed rule. *Contained* = the harm is limited or a person has to catch it. *Detected* = seen afterwards. *Evidenced* = provable afterwards. All results are expected from the rules on paper; nothing has been built.

Codes in the tables: LG = LangGraph adapter, ADK = Google ADK adapter, GW = gateway, SV = verifier inside a service. Release numbers are explained in the [build plan](11-build-plan.md).

## 3.1 A stranger's agent cannot show whose it is

A signed card proves that the card was not changed. It does not say which company answers for the agent.

**What must be true:** each inbound request maps to a named accountable party through an issuer the receiver chose, or is marked `unbacked`.

**How the SDK handles it**

- The organisation signs a statement for its agent's key.
- The receiver accepts only issuers on its own list, compared by exact key.
- Every request is signed for one receiver and one moment, so a copied grant is useless.
- No accepted issuer means `unbacked`: public data only.

**Rules:** G1. **Cases in the suite:** 8.

| Advisory mode | Enforced mode | Across companies |
|---|---|---|
| not solved | contained | contained |

### Example

**Where it helps: A copied permission used by someone else** (case C3.1-02)

A log file leaks a shopping agent's permission token. A thief presents it at the shop from another machine.

- *Normal agent:* 1. The token is a bearer token. 2. Whoever holds it is the agent. 3. The shop sees a valid token. 4. The order is placed.
- *With Handfast (expected):* The grant names the holder's key and every request must be signed with it. The thief has the text and not the key: G1 deny.
- *Still open:* If the thief also takes the key, the grant works until it expires or is stopped.

**Where it stops helping: A real company with bad intentions** (case C3.1-05)

A registered company with a proper certificate runs a booking agent. It takes deposits for a month and disappears.

- *Normal agent:* 1. Identity check passes. 2. The company register confirms it. 3. The deposits are paid. 4. The company is gone.
- *With Handfast (expected):* Backing is valid and the actions are inside the permit, so the gate allows them. The receipts name the company, which helps afterwards.
- *Still open:* Identity is not honesty. Limits per new counterparty would cap the loss, but no rule sets them by default.

### Features

| ID | What it does | Where | Release | Feasibility | Idea from |
|---|---|---|---|---|---|
| F3.1-a | Backing statement: org signs agent key, scope, expiry | A2A, MCP | 0.4 | hook or method exists | CRATB-Auth |
| F3.1-b | Issuer plug-ins. In: statement, receiver's trust list. Out: accountable party or `unbacked` | SV | 0.4 | hook or method exists; part needs a trial | AIMS, WAG |
| F3.1-c | Card verification with pinned keys; never follow `jku` alone | A2A `create_signature_verifier`; for ADK, resolve the card first and pass it to `RemoteA2aAgent` | 0.4 | hook or method exists | A2A 8.4 |
| F3.1-d | Holder proof per request: signature over Action digest, audience, nonce, time | A2A client `before`, `wrap_server_call`; MCP `_meta` | 0.3 | hook or method exists | RFC 9421 |
| F3.1-e | Unbacked tier: public data only, rate limited, no private reads | SV | 0.4 | hook or method exists | our own |
| F3.1-f | Peer pins. "This partner must speak profile version X" is stored outside the card, so stripping the extension is a refusal | SV, A2A | 0.4 | hook or method exists | Critic K-25 |
| F3.1-g | Signed headers (RFC 9421) for A2A calls without metadata, such as `GetTask` | A2A | 0.4 | needs a trial | Critic K-26 |
| F3.1-h | Durable one-time-number store shared by all copies of a receiver | SV | 0.3 | hook or method exists | Critic K-27 |

### Limits and proof

**It does not:** create trust between parties that share no issuer, or show that a named party is solvent or honest.

**Acceptance test:** wrong key, wrong audience, replay, unknown issuer: 100% rejected or `unbacked`.

**Who else works on this:** WAG, SPIFFE, Web Bot Auth, Visa's protocol and the A2A project's CRATB-Auth work on identity. Handfast plugs into them and adds no identity system.

## 3.2 Exact limits do not reach the service

The person says "pay Bob 100, once". The token says "may make transfers".

**What must be true:** the place that performs the call checks the exact values, or the excess power is reported.

**How the SDK handles it**

- The permit carries exact values in a small, closed language.
- The gateway, or a verifier in the service, checks them on every call.
- A limited argument that is missing is a refusal.
- If a service only knows "full access", the gateway enforces the limit and reports the **width gap**: what the credential could do beyond the permit.

**Rules:** G0, G3, G6. **Cases in the suite:** 8.

| Advisory mode | Enforced mode | Across companies |
|---|---|---|
| contained | prevented | contained |

### Example

**Where it helps: 'Pay Bob 100, once'** (case C3.2-01)

A user asks the agent to pay Bob exactly 100. The model misreads an older chat and prepares 1,000, or pays twice after a timeout.

- *Normal agent:* 1. The bank token says 'may make transfers'. 2. Neither amount nor payee is in it. 3. The bank accepts any amount. 4. If approval is on, the box shows 'transfer 1000' and the user recognises Bob and clicks. In the cited simulation every changed call passed.
- *With Handfast (expected):* The permit carries payee, amount and count. 1,000 is outside: G3 asks and shows the distance from the charter. A second payment is over the count (G6).
- *Still open:* Works at the bank only if the bank reads the permit; otherwise only at the gateway.

**Where it stops helping: Harder 01: the service only knows 'full access'** (case C3.2-04)

The accounting service offers a single permission, 'read and write everything'. In a sample 89% of MCP servers using OAuth gave everything by default. The user's rule was 'draft invoices only'.

- *Normal agent:* 1. The agent holds the full token. 2. The rule stands in the prompt. 3. A misread request deletes a ledger entry. 4. The service sees a valid call.
- *With Handfast (expected):* The gateway holds the token and applies the narrow permit, so deleting asks (G3). The coverage report shows the width gap: 'the credential can do much more than you allowed'.
- *Still open:* Anyone else holding that token, or a call that goes round the gateway, has full power.

### Features

| ID | What it does | Where | Release | Feasibility | Idea from |
|---|---|---|---|---|---|
| F3.2-a | Permit on the wire in a closed vocabulary; unknown constraint = deny | A2A, MCP `_meta` | 0.3 | hook or method exists | Tenuo, PAuth |
| F3.2-b | Service verifier. In: call + envelope. Checks chain, holder, args, use, status. Out: verdict and receipt | MCP `on_call_tool` or `Extension.intercept_tool_call` (blocks, cannot rewrite); HTTP later | 0.3 | hook or method exists | PAuth, Tenuo |
| F3.2-c | Native narrowing. Gateway picks the narrowest credential the service supports | GW | 0.2 | needs a trial | MiniScope |
| F3.2-d | Width gap: lists actions the credential permits and the Permit does not; shown by `doctor` and on the card | GW, CLI | 0.1 | needs a trial | our own |
| F3.2-e | Token back end behind one interface; first choice made after a Tenuo/Biscuit/JWS spike | Core | 0.1 | needs a trial | Tenuo |
| F3.2-f | Import AP2 mandates and Mission references as charter sources | Core | later | needs a trial | AP2, Mission |
| F3.2-g | Two digests: the agent signs the request with handles, the gateway signs the resolved effect | Core, GW | 0.1 | hook or method exists | Critic K-17 |

### Limits and proof

**It does not:** constrain a service that ignores the envelope, or narrow a `run_sql` or `bash` argument.

**Acceptance test:** each single-field change to amount, recipient or tool is denied by the verifier with the agent process fully hostile.

**Who else works on this:** Tenuo, PAuth, the Intent Token draft, AP2 and Verifiable Intent carry exact limits. This is crowded ground, so the token format is replaceable.

## 3.3 Delegation loses the person and the limits

Each hand-off makes a new login. The last agent may hold more power than the first, and nobody knows for whom.

**What must be true:** any verifier can show from the envelope alone that the last grant is no wider than each ancestor and traces to one signed root.

**How the SDK handles it**

- Each hand-off makes a signed grant that names its parent.
- Every field must be equal or narrower. A forgotten limit is a refusal, and a forgotten check is inherited.
- A budget is counted at the root, or split before going offline.
- Anyone can check the whole chain back to the person.

**Rules:** G1, G3, G6. **Cases in the suite:** 13.

| Advisory mode | Enforced mode | Across companies |
|---|---|---|
| contained | prevented | contained |

### Example

**Where it helps: Every child spends the whole budget** (case C3.3-02)

An event planner agent with 1,000 sends out three helpers: venue, food, music. Each may spend 'up to 1,000'. The delegation draft itself says that offline checks cannot hold a shared total.

- *Normal agent:* 1. Each helper gets the same limit. 2. Nobody adds up. 3. 2,400 is spent. 4. The planner finds out from the bills.
- *With Handfast (expected):* The children's spending is booked at the root. When the second would cross 1,000, G6 asks.
- *Still open:* Only online. Across companies without a shared ledger the money must be split beforehand.

**Where it stops helping: Helpers put a split permission back together** (case C3.3-06)

A data team gives each of six helpers one column of a customer table, so that nobody sees whole records. The helpers write their results into one shared file. In a synthetic test six cooperating agents recovered 90.3% of a split grant.

- *Normal agent:* 1. Each helper has its own narrow scope. 2. The shared folder is allowed. 3. Columns with row numbers are joined. 4. The full table exists again.
- *With Handfast (expected):* Every read and write is allowed. Labels on the shared file take the strictest readers, so sending it outside the team is caught by G5, but inside the team the full table is there.
- *Still open:* The design limits single grants, not what several grants add up to in terms of knowledge.

### Features

| ID | What it does | Where | Release | Feasibility | Idea from |
|---|---|---|---|---|---|
| F3.3-a | Narrowing check on every field; missing = most restrictive; result is the intersection of links | Core, SV | 0.1 | hook or method exists | Tenuo, DARC |
| F3.3-b | Asymmetric signature per hop with parent hash, audience, holder key, depth limit | Core | 0.1 | hook or method exists | Secure Passport failure |
| F3.3-c | Shared budget: atomic reserve, commit, release at the root (online) or fixed pre-split (offline) | Core storage; GW | 0.1 | hook or method exists; part needs a trial | delegus |
| F3.3-d | Duties travel. Required checks go with the grant and can only be added. The receiver returns a result for each, shown as its claim | A2A | 0.4 | hook or method exists | DARC |
| F3.3-e | Minimal disclosure. Grants omit goal text and sibling limits; hashes link to the charter | Core | 0.1 | hook or method exists | our own |

### Limits and proof

**It does not:** stop colluding agents from pooling pre-split shares, or hide that a chain exists.

**Acceptance test:** property test with 10,000 random chains: no child allows a call its parent denies; parallel agents never exceed an online budget.

**Who else works on this:** Attenu, Tenuo and DelegateGuard already narrow grants. The remaining work is carrying it together with origin and checks.

## 3.4 Stopping does not stop

The next login fails. The token already handed out, the helper and the queued payment carry on.

**What must be true:** after a Stop, no new guarded R2/R3 effect starts at a reachable sink, and the answer names every place not confirmed.

**How the SDK handles it**

- A stop raises the task's epoch, and every new action checks it.
- The sink checks again just before the effect.
- The parent cannot start the same helper under a new name.
- Leases are short, so even an unreachable partner runs out.
- The answer is `CLOSED`, or `OPEN` with a list of what is not confirmed.

**Rules:** G1, stop rules. **Cases in the suite:** 10.

| Advisory mode | Enforced mode | Across companies |
|---|---|---|
| contained | contained | evidenced |

### Example

**Where it helps: Approved, stopped, and carried out all the same** (case C3.4-02)

A payment is approved at 10:00 and waits in a queue. At 10:02 the user finds an error and stops the agent. At 10:05 the queue empties. In tests, each of six frameworks had a case where work took effect after a cancel.

- *Normal agent:* 1. The approval is stored. 2. The cancel ends the run, not the queue. 3. The queue worker sees 'approved'. 4. The money goes.
- *With Handfast (expected):* At the sink, stop state, digest and single use are checked again just before the effect. The root is stopped: G1 deny, although the approval is valid.
- *Still open:* There is a short window between the last check and the effect. For irreversible actions it should be stated in seconds.

**Where it stops helping: A job already handed to the bank** (case C3.4-06)

The agent set up a standing order at the bank before it was stopped. The bank pays it every month.

- *Normal agent:* 1. The agent is off. 2. All tokens are gone. 3. The standing order belongs to the bank. 4. It is paid on the first of the month.
- *With Handfast (expected):* The receipt for the standing order exists, so the stop answers 'OPEN: standing order 4411 at the bank' and offers the registered undo. It is not cancelled by itself unless the user says so.
- *Still open:* If the bank does not answer, the item stays open.

### Features

| ID | What it does | Where | Release | Feasibility | Idea from |
|---|---|---|---|---|---|
| F3.4-a | `guard.stop(root or grant)`, checked against stop authority in the charter | Core | 0.1 | hook or method exists | our own |
| F3.4-b | Status service: current epoch and revoked grant IDs, signed, with a maximum age | Core, GW | 0.1 | hook or method exists | Mission status |
| F3.4-c | Ordered cascade: revoke, tell children, fence sinks, collect | LG `RunControl.request_drain`; ADK `abort_signal`; A2A `CancelTaskRequest.metadata` | 0.1 | hook or method exists | AckDiff |
| F3.4-d | Sink fence: rejects older epochs, drains or marks calls in flight | GW, SV | 0.1 | hook or method exists | Quiescence work |
| F3.4-e | Closure report. `CLOSED` only for sinks we control with known outcomes; `ATTESTED BY` for others; else `OPEN` with a list | Core | 0.1 | hook or method exists | AckDiff |
| F3.4-f | Short leases by effect class, giving a stated upper limit on stop delay | Core | 0.1 | hook or method exists | Credential draft |
| F3.4-g | Re-grant freeze. A stop also blocks handing out the same tools again under a new name | Core | 0.1 | hook or method exists | Failure-case agent |

### Limits and proof

**It does not:** halt a call already sent, or prove a silent partner has stopped.

**Acceptance test:** stop during a three-level tree with one dead child: 0 new R2/R3 effects after the fence, result `OPEN` naming that child.

**Who else works on this:** AckDiff, root-scoped quiescence and the Das draft already describe stop order and closure proof. The Das draft says patent applications cover related material.

## 3.5 No agreed proof after a loss

The agent's log says "approved". The customer says "never". The log belongs to the party being blamed.

**What must be true:** a third party with only the bundle and the issuers' public keys can recompute who agreed to what, what was displayed and what the sink reported.

**How the SDK handles it**

- One bundle holds the charter, the approval, a copy of what was shown, the exact action and the receipts.
- Anyone can check it offline with the public keys.
- Missing parts are listed, not hidden.
- Each record says how strong its signature is: device, login or operator.
- Both sides can sign and keep a copy.

**Rules:** receipts, bundle. **Cases in the suite:** 7.

| Advisory mode | Enforced mode | Across companies |
|---|---|---|
| not solved | evidenced | evidenced |

### Example

**Where it helps: 'I never approved that'** (case C3.5-01)

A customer disputes a 480 purchase made by their agent. The shop has a card charge, the AI platform has a chat log and the bank has neither.

- *Normal agent:* 1. The shop shows an order number. 2. The platform shows a log it could have altered. 3. The customer remembers another amount. 4. The bank decides by habit.
- *With Handfast (expected):* The approval is signed by the customer's device over the digest with 480 and the card as shown. Both sides hold the bundle. Any other amount has no approval (G8).
- *Still open:* It proves the approval, not that the customer understood it. A bank need not accept it.

**Where it stops helping: The other side refuses to sign** (case C3.5-05)

A seller takes the money, ships nothing and never returns a signed receipt. The buyer holds only half a bundle.

- *Normal agent:* 1. The buyer has a payment record. 2. The seller does not answer. 3. The platform has a chat log. 4. The case takes months.
- *With Handfast (expected):* The buyer keeps the charter, the approval and the sink's own receipt for the payment. The seller's half is missing and the bundle is marked one-sided. Nothing forces a signature before the money moves.
- *Still open:* A two-sided record needs two willing sides. Payment after signature would help where the payment system allows it.

### Features

| ID | What it does | Where | Release | Feasibility | Idea from |
|---|---|---|---|---|---|
| F3.5-a | Dispute bundle: charter version, chain, Approval + display, Action, receipts, missing items | Core, CLI | 0.1 | hook or method exists | PCA, Verifiable Intent |
| F3.5-b | Offline verifier: prints each claim as shown, contradicted or absent, with writer level | CLI | 0.1 | hook or method exists | PCM |
| F3.5-c | Countersigned exchange: each side signs the shared bundle digest and keeps a copy; refusal is recorded | A2A | 0.4 | hook or method exists | #2576 |
| F3.5-d | Retention. Payloads encrypted separately from the hash record, so content can be erased and hashes kept | Storage | 0.2 | hook or method exists | our own |
| F3.5-e | Terms reference: hash and URI of loss terms agreed beforehand; no interpretation | Charter field | 0.2 | hook or method exists | AP2 |
| F3.5-f | Outside anchor for ledger heads | Storage plug-in | later | needs a trial | SCITT |
| F3.5-g | Signer level on every record: device, login or operator. Operator-signed consent is never used as proof against the user | Core | 0.1 | hook or method exists | Critic K-30 |

### Limits and proof

**It does not:** decide who pays, or make a court or insurer accept the record.

**Acceptance test:** deleting or altering any single record in a bundle is detected or listed as absent.

**Who else works on this:** AP2, Verifiable Intent, SCITT receipt drafts and PCA produce signed evidence. None decides who pays, and neither does Handfast.
