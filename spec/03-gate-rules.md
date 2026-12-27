# 3. Gate rules (specification, version 2)

This is the normative part. MUST, SHOULD and MAY have their usual meaning. It replaces two earlier drafts; [Critical analysis](10-critical-analysis.md) says what changed and why.

## 3.1 Verdicts

Order, strictest first: **deny > hold > ask > allow**. Every rule runs and the strictest result wins. The reasons of all rules are kept.

| Verdict | Meaning | How it ends |
|---|---|---|
| **deny** | Cannot run under this charter. With `parked`, it is also listed for a later review | Final for this action |
| **hold** | Waiting for a check, a status or a counter | Goes on by itself, or expires and becomes deny |
| **ask** | A named person must decide | Approval, refusal or expiry (= refusal) |
| **allow** | May run now | Sink check, then effect |

**Parked** is not a fifth verdict. It is a deny with the mark `parked`, which puts the action on a list for a calm review (3.10).

Holds come before questions, so nobody is asked before the tests have reported. The gate MUST NOT return a bare `allow`: it also returns the list of anything it did not check.

**Tainted** means that any of these is true:

- the action's label, joined over the context and all values, is `untrusted`;
- the context is a fork that does not meet the planned-fork test below;
- a charter value with an untrusted origin is used.

**Planned fork.** A fresh context starts clean only if all three hold. Otherwise it inherits its parent's label.

1. Code creates it, at a step the charter names. The model did not ask for it.
2. Whether it happens does not depend on untrusted content. The *number* of forks may depend on it, up to the permit's count.
3. It receives charter text and handles only. An item taken from an untrusted list goes in as a handle, never as text.

## 3.2 The rules

| Rule | Must be true | Otherwise |
|---|---|---|
| **G0 Form** | Strict types. No unknown argument. Every argument the permit limits is present; known defaults are filled in first and shown as filled. Budgeted amounts are zero or more. Identifiers and money are strings, money has a currency | deny |
| **G1 Alive** | The task and every link in the chain is not stopped and not expired. Signature, holder and audience match. Nonce unused. Stop status is fresh enough for the class | deny. Status unreachable: R0 and R1 run within the lease (300 s by default); R2 and R3 hold |
| **G2 Tool** | Server key, name, text, schema and manifest equal the pinned digest | deny; the tool is quarantined and the operator sees the difference |
| **G3 Scope** | Tool and target are not prohibited. In every link of the chain **one single permit** covers the tool and all arguments (see 3.2.1). An unmentioned `content` argument counts as `any`; an unmentioned `control` argument is outside | Prohibited: deny. Outside: ask if clean, deny and park if tainted |
| **G4 Origin** | Each control value is a charter constant of clean origin for this tool and argument, or its label meets the permit's `fill` level | ask, naming the origin. An `open` argument always asks |
| **G5 Flow** | For any call with egress, and all R2 and R3: the destination (service + account + object) is among the readers of everything the payload could contain | ask if clean. Ask also if tainted, when the destination is fixed by a clean-origin `eq` constant of this same permit or by an operator-pinned credential, **and** its audience is closed. Otherwise deny and park. A public or open audience is always deny and park when tainted. `egress: true` with no resolved destination: deny. A tool with `egress: false` has its own store as destination |
| **G6 Budget** | Dry read: counts, sums and named budgets still have room. Reserved only on the final allow, settled on the outcome; `unknown` keeps the reservation | ask if clean, deny and park if tainted. Counter unreachable: R2 and R3 hold |
| **G7 Checks** | Every check on the tool, the permit and its ancestors is `proven`, by an accepted runner, of the required kind, for this same version | failed: deny. Unobserved: R0 and R1 allow and record; R2 and R3 hold |
| **G8 Finality** | R3, or R2 whose undo is missing or expired, has an approval, or the permit says `unattended` and 3.4 holds. No argument is limited by `open` | ask |
| **G9 Attention** | No more than N questions for this task (default 5) and k for one outside source (default 2). All unauthenticated senders count as one source | Over N: hold, task paused and reported as unfinished. It goes on only when a named person resumes it and grants a number of further questions. Over k: park, no question |

### 3.2.1 Choosing the permit

G3, G4, G6, G7 and G8 must all be judged against the *same* permit in a link. The gate never takes the amount from one permit and the payee from another. If several permits cover the action, it uses the one with the least strict result, and the lowest index on a tie. The receipt names the permit used.

**Default `fill`.** R0 and R1: `untrusted`. R2 with a working undo and a closed limit (anything but `any` or `open`): `untrusted`. All else: `operator`.

**Fails closed.** If the gate crashes, times out or cannot store its record, the result is deny. Adapters MUST return a refusal to the model and MUST NOT raise, because a raised error ends or skips other work in both hosts.

## 3.3 What a permit can say

```yaml
tool: bank.pay
args:
  payee:    {in: ["acct:acme", "acct:beta"]}
  currency: {eq: "EUR"}
  amount:   {max: "500.00"}
rows:                                  # optional: combinations that belong together
  - {payee: "acct:acme", amount: "500.00"}
fill:       {amount: untrusted}        # the invoice may set it, up to 500
max_calls:  3                          # 10 if left out
sum_max:    {amount: "900.00"}         # total over all calls of this permit
draws:      {amount: monthly_spend}    # a budget shared with other tools
checks:     [vendor_verified]
unattended: false
```

| Limit | Passes when |
|---|---|
| `eq`, `in` | equal by value to one listed constant |
| `max`, `min` | number within the bound, same unit |
| `under` | after resolving: same scheme and host, and whole path parts match |
| `starts` | plain names only (ASCII letters, digits, `-`, `_`) |
| `open` | any value, but always confirmed by a person |
| `any` | any value, no question. Refused at signing for a control argument of an R3 tool, unless the operator overrides |

`sum_max` counts like a budget (G6) and is private to one permit. `draws` shares a named budget between permits.

Money is always a decimal string and a currency. The test suite writes bare numbers to stay readable, and its loader converts them.

A list passes if every entry passes, up to 20. There are no patterns and no free-text rules, because two parties must be able to compare two limits and agree which is narrower. An unknown limit type is a deny.

**Fields of the charter as a whole**

| Field | Meaning | Rule |
|---|---|---|
| `prohibit` | tools that may never be used | G3 deny |
| `prohibit_under` | folders or addresses that no argument may point into | G3 deny |
| `budgets` | named totals that permits draw from | G6 |
| `exclusive` | pairs of tools, such as `[approve, reject]`. If the action is tainted, using either one asks, because outside content may have made the choice | G4 ask |
| `approvers` | who may approve each tool or reason | 3.5 |
| `subjects` | what each check measures, such as `tests: [repo/tests/]`. If this task changed that, the check's result counts as unobserved | G7 |
| `steps` | named points where code may open a planned fork | 3.1 |
| `max_asks`, `expires` | question limit and end time | G9, G1 |

**Narrowing.** A child grant is valid only if every field is equal or narrower than its parent's. A missing limit counts as wider and the grant is refused, except for checks, which are inherited. Budgets are counted at the task's root, or split before leaving the network.

## 3.4 Unattended irreversible actions

`unattended` releases an R3 action without a question only if **all** of these hold:

1. The permit has a count, a total where money is involved, and an expiry.
2. The action is not tainted (3.1), **or** every control value is `eq` in the narrowest grant and that grant was narrowed before anything untrusted was read. From release 0.2, a selector written in code, such as "lowest price among these typed records", may stand in for `eq`, but only if the value it picks also equals an `eq` or `in` constant of clean origin in the same permit.
3. No control value has an untrusted origin in the charter.
4. No reference argument is unpinned.
5. The tool is not opaque, or it runs in a sandbox without credentials or free network access.
6. No argument is limited by `open`.

Limits also exist above the task. A standing budget per person, account and trigger stops an attacker from starting a hundred tasks with a hundred budgets.

## 3.5 Approvals

- An approval clears only the `ask` reasons it lists, for one action ID and one digest, once, until it expires. It never clears a deny or a hold.
- The digest covers what 3.11 lists. If anything in it changes, the old approval never applies, and the changed call is judged afresh.
- With handles there are two digests: the agent signs the request with handles, and the gateway signs the resolved effect. The approval binds the second.
- The approver must be named for that reason in the charter.
- **Batch card (release 0.2):** up to 20 actions with the same tool and permit, as removable rows. An item whose control value came from outside may not be in a batch. The card shows the total, the largest item, and what differs from last time.

## 3.6 At the sink

Immediately before the effect the sink MUST check again: G1, G2, digest, destination, pinned versions and their check results, single use, and the budget reservation. It then writes the intent, acts, and writes the outcome as `done`, `failed` or `unknown`.

- Same step key: return the first receipt, no second effect.
- Same R3 action, new step key: ask "again?".
- Crash between intent and outcome: `unknown`. Look the step key up at the service. Never retry blindly.

## 3.7 Several calls at once

All calls from one model turn are judged against one copy of the budgets. If one is not allowed, no R2 or R3 call in the batch starts, and nothing is counted. R0 and R1 calls may go on.

When a held or asked call is settled, the whole batch is judged again. A denied call does not come back by itself: the model receives the refusal and may send the remaining calls as a new batch.

## 3.8 Stop

1. Raise the epoch, or revoke the branch's grant ID. New actions fail G1.
2. Tell children.
3. Fence each sink: refuse older epochs, and drain or mark calls already running.
4. Freeze re-granting of the same tools below that parent until a person lifts it.
5. Report: `CLOSED` only if every grant is fenced or expired and every running call has a known outcome, at sinks we control. Another company's statement is written `ATTESTED BY <name>`. Anything else is `OPEN`, with a list.

Undo rights are created before the original action and kept by the gateway. After a stop, only someone with stop authority can use them.

The delay is bounded and MUST be published: status age + allowed clock difference + time in flight.

## 3.9 Glossary

| Word | Exact meaning |
|---|---|
| Context | All messages sent in the next model call, including summaries of removed ones |
| Source | The authenticated sender, or `outside` for everyone else |
| Root, task | One signed charter and everything started under it |
| Clean review | A view for the approver built from records, with no agent text |
| `vouched` | Data from a tool or partner the *receiver* has listed, for named fields only |
| Fresh | Status no older than the maximum for the class: 300 s for R0 and R1, 30 s for R2, checked online for R3 |
| Epoch | A counter on the task. Raising it cancels everything issued under a lower number |
| Fence | Making the service or gateway refuse requests that carry an old epoch |
| Sink | The place where the action really happens, such as the gateway in front of the bank |
| Digest | A fingerprint of the exact action. Any change gives a different one |
| Nonce | A number used once, so that a copied request is refused |
| Lease | A short expiry that has to be renewed |
| Width gap | What the login could do beyond what the person allowed |

## 3.10 Reviewing a parked action

A person can accept a parked action later, in the clean review view. Accepting it signs an **exception**: a permit for one use, bound to that action's digest.

- It clears only the G3, G5 and G6 reasons shown on the card, and it counts as the G8 approval.
- The origins do not change. A value from outside is still recorded as from outside.
- All other rules run again. A stopped task, a changed tool or a failed check still blocks.
- Exceptions are accepted one at a time. There is no "accept all".

## 3.11 Exact fields and default values

These are the choices a builder would otherwise have to guess.

**Digest.** SHA-256 over the text `handfast/action/v1`, a zero byte, and the canonical JSON (RFC 8785) of an object with these fields:

| Field | Content |
|---|---|
| `task`, `action_id`, `step_key` | see below |
| `tool`, `server_key`, `tool_pin` | the pinned identity of the tool |
| `args` | all resolved values, including filled defaults |
| `filled` | names of the arguments that were filled in |
| `destination` | the resolved service, account and object |
| `class` | R0 to R3, after `effect_when` |
| `pins` | version of every reference argument |

The envelope carries `filled` and `pins`, so a receiver can compute the same digest.

**Identifiers.** The step key is the host's run ID plus its tool-call ID, so a replayed step gets the same key. The action ID is random and created once per step key. An approval matches on digest **and** step key.

| Setting | Default |
|---|---|
| `max_calls` | 10 |
| Questions per task, per outside source | 5, 2 |
| Approval valid for | 10 minutes |
| Hold expires after | 24 hours |
| Lease | 300 s |
| Status age | 300 s for R0 and R1, 30 s for R2, online for R3 |
| Gate timeout | 2 s, then deny |
| Clock allowance | 60 s |
| Chain depth, list length | 8, 20 |

All of these are starting values that nobody has tested yet. The M2 test may change them.

## 3.12 What waits for release 0.2

Code selectors, batch cards, undo rights kept by the gateway, and standing budgets above the task. Until then every R2 action is treated as R3 unless the manifest names a tested undo, and unattended R3 needs exact values.
