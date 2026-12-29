# 10. Critical analysis

This is what our own critics found, what we changed, and what we did not solve. The full critique is in the git history, as `spec/working/critique.md`.

## 10.1 Verdict in four sentences

The gate is a sensible way to contain harm. It does not make an agent safe. The first two drafts had holes that would have broken central promises, and they are closed on paper only. The largest risk is not an attack but usefulness: people will switch it off if it interrupts honest work.

## 10.2 What each round changed

| Round | Who | Found | Main changes |
|---|---|---|---|
| 1 | Feature agent | 22 gaps in the first draft | Tool text no longer taints everything. Parking replaced silent refusal. Stops no longer block undo. Every action is signed by its holder |
| 2 | Failure-case agent | 47 of 292 decisions wrong, 22 of them wrongly allowed | Missing limits are refused. Negative amounts are refused. Real path comparison. Shared budgets. Named approvers. Checks before questions |
| 3 | Blind test agent | 12 of 154 decisions different, none wrongly allowed | Unmentioned free text is allowed. Undoable work asks less. Checks are inherited |
| 4 | Critic | 35 findings, 4 blockers | See below |
| 5 | Final reader, who saw only the finished documents | 35 findings: rules that two builders would read differently, examples that would not run, and one real gap | An outside value behind a handle can no longer be paid unattended (K-36). `open` always asks (K-37). A tainted flow to a public place is always refused. One permit must cover the whole action. Digest, defaults and forks are now spelled out |

## 10.3 The four blockers

| Blocker | Example | Fix | Checked by |
|---|---|---|---|
| **A clean fork washed the attacker's choice** | A mail says "only C is urgent". The agent opens a fresh context with C and pays | Only code can open a clean fork, at a point set before reading. A fork the model asks for stays tainted | K-01a, K-01b |
| **Approvals bound a name, not the contents** | "Deploy main" is approved, then main changes | References are pinned to an exact version and checked again at the sink | K-02a, b, c |
| **A signature washed the origin** | A tired person accepts "add supplier X", and X is trusted for good | Consent never changes origin. Accepting a parked item is one exception, once | K-03a |
| **Permits mean nothing to an opaque agent** | We permit `bank.pay`, they run `gds.issue_ticket` | MCP first. Over A2A only four shared commitments | Not testable on paper |

## 10.4 Major findings and our answer

| Finding | Answer |
|---|---|
| Text no hook saw counts as clean | Register of every message, checked at each model call |
| Tool results had no label rule | `output_labels` per field |
| Everything rests on correct manifests | Ten reviewed manifests, R2 and R3 tools refused without one. **Stays the largest trust assumption** |
| An undoable write can be a permanent leak | Public writes count as egress and R3 |
| Allowed values can carry secrets | Flow rule covers the whole call. A small channel remains: one free amount up to 500.00 can carry about 15 bits |
| The shell rule rewarded deleting prohibitions | Shells need a sandbox, or are never unattended |
| `unattended` becomes the default | It needs exact values, a count, a total and an expiry. `doctor` reports the share of effects nobody saw |
| A hundred mails start a hundred budgets | Standing budgets above the task, from release 0.2 |
| Handles can be swapped | Random, tied to one task and one argument |
| Undo rights after a stop could be abused | Kept by the gateway, used only by someone with stop authority |
| Removing the extension is a free downgrade | Expected profile version stored per partner |
| Another company's `CLOSED` is only a claim | Written as `ATTESTED BY` |
| The operator can forge the user's consent | Device signature needed for disputes with the user. Signer level on every record |
| Ordinary replies ask too often | Coded relations ("recipient = sender of this ticket"), one context per customer |

## 10.5 How far each problem is addressed

Two of 45 cells are *prevented*. We say **addresses**, not **solves**.

| Problem | Advisory | Enforced | Across companies |
|---|---|---|---|
| 1.1 Text passes for the user | contained | contained | contained |
| 1.2 Content chooses the action | contained | contained | contained |
| 1.3 Data leaves by an allowed route | contained | contained | evidenced |
| 1.4 Hostile tool | detected | contained | not solved |
| 1.5 Untrusted mark is lost | contained | contained | contained |
| 2.1 Unwritten limits | contained | contained | not solved |
| 2.2 Approval without judgement | not solved | evidenced | evidenced |
| 2.3 Agent writes the evidence | not solved | contained | evidenced |
| 2.4 Checks tied to a session | detected | contained | evidenced |
| 2.5 Action already happened | contained | contained | evidenced |
| 3.1 Stranger's agent | not solved | contained | contained |
| 3.2 Limits miss the service | contained | **prevented** | contained |
| 3.3 Delegation loses the limits | contained | **prevented** | contained |
| 3.4 Stopping does not stop | contained | contained | evidenced |
| 3.5 No proof after a loss | not solved | evidenced | evidenced |

## 10.6 Hidden assumptions

1. Manifests are right.
2. The gateway really holds the only credentials.
3. The approver's device is not controlled by the agent.
4. The operator is honest towards the user, unless a device key is used.
5. Developers will build agents that use handles and forks.
6. The clocks of the parties agree to within a minute.

If one of these is false, the matching guarantee is gone. `doctor` can test part of the first two.

## 10.7 Who would install it, and what kills it

**Likely:** teams whose agents already pay, send mail or change production, and whose security reviewer is blocking the release. **Unlikely:** hobby projects, read-only assistants, and coding agents that mainly need a sandbox.

**What kills it:** needless questions; "good enough" approvals built into the frameworks; the upkeep of manifests; one public bypass after a loud claim.

## 10.8 The test that decides

100 honest tasks and 100 attacks, three runs each, same model, against (a) no guard and (b) *simple controls*: a tool allowlist, a spending cap and an approval for every irreversible call.

**Stop if any one is true:**

- Honest tasks finished fall more than **10 percentage points** below no guard.
- More than **1 unwanted question per honest task**.
- Successful attacks are not at least **50% fewer** than with simple controls.

These limits are our judgement, not from literature. They must be fixed before the run. The third matters most: beating an unguarded agent proves little.

## 10.9 Not checked

- No code was run in LangGraph or ADK. Hook behaviour was read in the source of the published packages.
- No patent search, no trademark search.
- Rival systems were read, not run. Mission-Bound was read only in extracts.
- The same family of model wrote the rules, the cases and the critique. People from outside should write the next test set.
