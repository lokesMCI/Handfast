# Core design v0 (input for the feature, failure-case and critic agents)

Working name: **Handfast** (free on PyPI and npm on 26 Dec 2026; trademark not checked).

## Shape
Three things, in this order of importance:
1. **SDK** (Python first) that sits beside LangGraph and Google ADK. It does not replace them. Three modules with the names the user uses: `handfast.hijacking`, `handfast.oversight`, `handfast.authorization`, over one shared core.
2. **Profile**: an A2A extension plus MCP `_meta` fields, so the same guarantees cross to another agent or company. Not a rival to A2A. A2A main/1.1-rc section 7.6.4 leaves scope, validity and revocation of authorization to extensions.
3. **Breakage suite**: public cases a normal agent fails, runnable against any product.

## First principle
All 15 problems are one event: a fact that somebody had is missing at the place where the effect happens. So:
> Nothing takes effect unless the place where it takes effect can check, without trusting the model, where the request came from, what the person agreed to, that the required checks ran, and that it is still wanted.
Four facts: **origin, agreement, checks, liveness**. Hijacking = origin lost. Oversight = checks/agreement missing. Authorization = agreement/liveness cannot travel.

## Seven objects
| Object | Holds | Written by |
|---|---|---|
| **Charter** | goal text; permits; prohibitions; data flows allowed; budget; checks required; expiry; each limit marked `stated`, `asked` or `defaulted` | the person (signed); versions append |
| **Label** | integrity (`principal` > `operator` > `vouched` > `untrusted`), readers (who may see it), source, parents | the enforcement point, never the model; remote labels may only restrict |
| **Grant** | narrowed copy of the charter for one holder key and audience, parent hash, root id, epoch, lease | the delegator; signed per hop |
| **Action** | tool, exact args, label per arg, destination account, effect class, digest (RFC 8785) | SDK |
| **Approval** | digest, reason codes it clears, what was shown (hash), approver identity, expiry, one use | the approver's device or an authenticated approval service |
| **Receipt** | verdict, checks proven / failed / unobserved, effect outcome, prior receipt hash | the sink or gate, not the agent |
| **Stop** | root id or branch, new epoch, signed; answered by closure receipts | whoever may stop |

A **Permit** inside a charter or grant: `{tool, args:{name: constraint}, fill:{name: min_integrity}, max_calls, sum_max:{arg:n}, unattended: bool, checks:[...]}`. Closed constraint vocabulary: `eq, in, max, min, prefix, any`. No regex, no free text rules.

A **Manifest** per tool (pinned by digest): role of each arg (`control` = picks target, amount, command, address; `content` = free text), effect class, destination resolver, undo action. Unknown role = control. Unknown class = R3. Written or approved by the operator, not taken from the server's own annotations.

## Effect classes
R0 observe, nothing leaves. R1 undoable by us (versioned file). R2 compensable (undo action registered, e.g. cancel booking). R3 irreversible or unknown (sent mail, payment). R2 without a registered undo counts as R3.

## The gate: fixed code, all rules run, strictest verdict wins: deny > ask > hold > allow
"Tainted" = the action or context includes `untrusted`.
| Rule | Check | If it fails |
|---|---|---|
| G0 | strict schema, known fields, exact types, canonical form | deny |
| G1 | root not stopped; chain valid; not expired; holder and audience match; status fresh enough for the class | deny; status unreachable: R0/R1 allow within lease, R2/R3 hold |
| G2 | tool manifest pinned and unchanged | deny (quarantine until operator re-approves) |
| G3 | not prohibited; a permit covers tool and args in every link | prohibited: deny. Outside: untainted -> ask (amendment); tainted -> **quiet refusal**: deny, listed in the end summary, no prompt |
| G4 | each control arg is a value the charter itself lists, or its label meets the permit's `fill` level | ask, showing the origin |
| G5 | every reader rule on data in the payload admits the destination account (not host) | untainted: ask; tainted: deny |
| G6 | budget reserved atomically at the root | untainted: ask; tainted: deny |
| G7 | each required check: proven / failed / unobserved | failed: deny. Unobserved: R0/R1 allow and record; R2/R3 hold |
| G8 | R3 needs an approval on this digest, unless the permit says `unattended`; tainted + R3 + unattended allowed only if all control args are charter values | ask |
An Approval clears only the ask reasons it lists, for one digest, once. It never clears a deny. At the sink, G1, digest and single use are checked again immediately before the effect.

## How an argument gets its label (the model writes plain strings)
**Match, reference, or taint.** (a) equals a value the charter lists -> `principal`; (b) passed as a handle (`hf:v12`) to a stored value -> that value's label; (c) otherwise -> the join (lowest integrity, intersect readers) of everything in the context. A tool-less reader model can turn untrusted text into one typed value behind a handle so the planner's context stays clean; the value stays `untrusted`.

## Modes
- **Advisory**: in-process hooks. Protects against a misled model, not hostile code. 
- **Enforced**: a gateway outside the agent holds the real credentials and runs the gate and sinks. The agent has nothing to use without it.
- **Federated**: enforced plus the profile between organisations.

## Per problem
- 1.1 Contained, not solved: text's claimed role gives no power; labels come from the channel.
- 1.2 G3, G4, G8. Residual: attacker can pick among values the person allowed.
- 1.3 G5 with destination = service + account + object. Rendering links/images to the user is also a sink.
- 1.4 Pinned manifest; tool text may only affect calls to its own tool (its text is labelled `untrusted` for any other tool); new version quarantined.
- 1.5 Label stored with memory and sent in messages; summary inherits the join; missing label = untrusted.
- 2.1 Charter builder: compares permits with tool effect classes, asks at most 3 questions from fixed templates, marks the rest `defaulted` = ask when reached. Amendments append.
- 2.2 Approval card built by code from the action, not by the agent; shows consequence, origin of each control value, distance from charter; attention budget: after N asks in a task, pause instead of asking more; optional planted test cards measure catch rate.
- 2.3 Evidence comes from sinks and gateway. The agent's story goes to the judge separately, marked. Model judges may only tighten.
- 2.4 Root id, checks and epoch travel inside the grant; no grant, no credential; ledger groups by root over sessions and agents; reconcile sink logs with receipts to find orphans; coverage report at start.
- 2.5 Effect class; outbox holds R2/R3 until the verdict; intent logged before effect; undo registered first; batch of parallel calls judged before any starts.
- 3.1 Backing statement: org signs for agent key; org shown by an issuer the receiver already accepts (pluggable: SPIFFE, Web Bot Auth, CRATB-Auth, X.509, vLEI). No accepted issuer = `unbacked`, R0 only. The profile does not invent trust.
- 3.2 Permit travels to the service; small verifier library for services and MCP servers; for services that do not adopt it, the gateway uses the narrowest native credential and reports the **width gap**.
- 3.3 Chain narrows field by field, missing = most restrictive; shared budgets either pre-split (offline) or reserved at the root (online).
- 3.4 Stop raises the epoch; order: revoke, tell children, fence sinks, collect closure receipts; answer is `CLOSED` or `OPEN` with the named unknowns.
- 3.5 Dispute bundle: charter + approval as shown + action + receipts, signed by both sides, held by both. Loss terms are referenced, not decided.
