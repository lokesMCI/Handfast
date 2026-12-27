# 2. Concepts and architecture

## 2.1 The first principle

The 15 problems look different, but they share one event: **a fact somebody had is missing at the place where the effect happens.**

| Missing fact | Question nobody can answer at that moment | Area |
|---|---|---|
| **Origin** | Who wrote this value, the person or a web page? | Hijacking |
| **Checks** | Did the required tests and approvals run, and who says so? | Oversight |
| **Agreement** | What exactly did the person agree to, in what amount, for whom? | Oversight and authorization |
| **Liveness** | Is this still wanted, or was it stopped a minute ago? | Authorization |

So the whole design is one sentence:

> Nothing takes effect unless the place where it takes effect can check, without trusting the model, where the request came from, what the person agreed to, that the required checks ran, and that it is still wanted.

The model may be fooled. The gate does not read the model's reasoning or any text that claims to be from the user. It reads records.

## 2.2 What is in the box

```
            person                         operator
              | signs charter,               | pins tools,
              | approvals, stops             | writes manifests
              v                              v
 +------------------------------------------------------------+
 |  Host: LangGraph or Google ADK agent (not replaced)        |
 |   model  <->  adapter hooks  <->  tools, memory, helpers   |
 +------------------|-----------------------------------------+
                    | Action (tool, exact values, origins)
                    v
 +------------------------------------------------------------+
 |  Handfast core                                             |
 |   hijacking        oversight          authorization        |
 |   labels           charter builder    grants, chain        |
 |   handles, reader  approval cards     budgets              |
 |   flow rule        checks, outbox     stop, status         |
 |   tool pins        coverage           receipts, bundle     |
 |                 GATE  (rules G0 to G9, fixed code)         |
 +------------------|-----------------------------------------+
                    | allow only
                    v
 +------------------------------------------------------------+
 |  Sink (where the action really happens): a gateway that     |
 |  holds the credentials, checks again, acts, writes receipt |
 +------------------|-----------------------------------------+
                    v
       bank, mail, repository, another company's agent
                                    (profile on MCP and A2A)
```

**Three modules, one core.** `handfast.hijacking`, `handfast.oversight` and `handfast.authorization` are what you import. They share one gate, because an attack usually crosses all three: a planted page (1.2) uses a tired approval (2.2) to spend a permission that was too wide (3.2).

## 2.3 The seven objects

These are the objects people and services exchange. Three smaller records support them: a **Permit** (one line of a charter or grant), a **Manifest** (the facts about one tool, 2.4) and a **Check result** (proven, failed or unobserved, and who says so).

| Object | What it holds | Who writes it |
|---|---|---|
| **Charter** | Goal; permits; prohibitions; named budgets; allowed data flows; required checks; approvers; who may stop; expiry. Each limit is marked `stated`, `asked` or `defaulted` | The person reviews and signs. Changes are new versions |
| **Label** | Integrity (`principal` > `operator` > `vouched` > `untrusted`), readers, source, parents | The adapter or gateway, never the model |
| **Grant** | A narrowed copy of the permits for one key and one audience; hash of its parent; lease (a short expiry that must be renewed) | Whoever delegates; signed at each hop |
| **Action** | Tool, exact values, origin of each value, destination, effect class, pinned versions, action ID, step key | The SDK |
| **Approval** | One action ID and digest (a fingerprint of the exact action), the reasons it clears, a hash of what was shown, who approved, expiry, one use | The approver's device or a login-protected approval service |
| **Receipt** | Verdict, reasons, each check as proven, failed or unobserved, the outcome, and who wrote it | The sink or gate |
| **Stop** | The task or branch, a new epoch (a counter; raising it cancels everything older), a signature; answered by a closure report | Anyone the charter names |

A signature gives **consent**, never **origin**. If a supplier's account number came from an email, it stays marked "from an email" even after a person signs a charter that contains it.

## 2.4 Two facts about every tool

The operator approves a **manifest** for each tool. It is the largest trust assumption in the design: a wrong manifest silently weakens the rules.

| Manifest field | Meaning | If unknown |
|---|---|---|
| Argument role | `control` picks the target, amount, address or command. `content` is free text | control |
| Effect class | see below | R3 |
| `server_key` | which server the tool must come from | tool refused |
| `destination` | how to work out the service, account and object from the arguments and the login | refused if `egress` is true, otherwise the tool's own store |
| `effect_when` | class depends on the target (a workflow file is not an ordinary file) | not used |
| `egress` | does anything leave, including search words and web addresses | true |
| `refs` | arguments that point at something that can change, such as a branch name | card says "may change" |
| `undo`, `undo_until` | the action that reverses it, and until when | none, so R3 |
| `output_labels` | integrity and readers of each result field | untrusted, readers = owner of the store |
| `checks` | checks the tool always needs | none |
| `opaque` | shell, SQL, browser: arguments that cannot be judged | must be declared for known kinds |

| Class | Meaning | Example |
|---|---|---|
| **R0** | Look. It changes nothing. It may still send something out, which rule G5 judges | Read a file, search the web |
| **R1** | We can undo it ourselves | Edit a versioned file |
| **R2** | A registered action reverses it, for now | Book a room that can be cancelled |
| **R3** | Cannot be undone, or we do not know | Send mail, pay, publish, deploy |

A reversible write to a place with more readers than the data allows is still a leak, so it counts as R3.

## 2.5 How a value gets its origin

The model writes plain text, so the SDK has to work out where each value came from. The rule is **match, reference, or taint**:

1. **Match.** The value equals a constant the charter lists for this same tool and argument. It gets the origin recorded in the charter.
2. **Reference.** The value is a handle such as `hf:v12`. It gets the origin stored with the handle. Handles are random, tied to one task and one argument, and useless anywhere else.
3. **Taint.** Otherwise it gets the lowest origin, and the smallest reader list, of everything the model had in front of it.

At every model call the adapter compares each message with its register of labelled content. **A message that is not in the register is untrusted.** That catches text a graph node fetched by itself.

## 2.6 Working after reading something untrusted

One web page makes the whole context untrusted. Without a way out, an agent becomes useless in minutes. There are four ways out:

| Way out | What happens | Cost |
|---|---|---|
| **Carry on** | R0, R1 and R2 with a working undo and a closed limit continue without questions | Content can steer undoable work |
| **Handles** | A second model with no tools reads the page and returns one typed value. The planner sees only `hf:v12` | The agent must be built for it |
| **Planned fork** | Code, following a step in the charter, opens a fresh context for each invoice or ticket before the untrusted text is read. It carries charter text and handles only, and items from an untrusted list go in as handles (exact test in 3.1) | Needs a plan. A fork the *model* asks for stays tainted |
| **Park** | A new request in a tainted context is refused without a prompt and listed for a calm review. Accepting it gives one exception for one action, not a new standing permission | The work waits |

Whether real agents finish real work this way is **not known**. The build plan tests it before anything else.

## 2.7 Three modes, three promises

| Mode | What runs | What it can promise |
|---|---|---|
| **Advisory** | Hooks inside the agent's process | Holds against a *misled model*. Hostile code in the same process can walk around it. Its receipts are not proof |
| **Enforced** | A gateway outside the agent holds the credentials | Holds for every effect that needs those credentials |
| **Federated** | Enforced, plus the profile between organisations | Your side is enforced. The other side's statements are signed claims |

## 2.8 What a run looks like

1. The person writes a goal. The charter builder drafts permits, finds missing limits for risky tools, asks at most three fixed questions, and the person signs.
2. `handfast doctor` lists every route it cannot see and proves that a blocked call is blocked.
3. The agent works. Each tool result gets a label.
4. Each tool call becomes an Action. All calls from one model turn are judged together before any starts.
5. The gate runs rules G0 to G9. The strictest result wins.
6. On `ask`, code builds a card from the Action. The agent's own words are off by default.
7. The sink checks again, writes "about to act", acts, and writes the receipt.
8. A helper gets a narrower grant with the same task ID, checks and stop switch.
9. At the end the person sees what was done, refused, parked and left open.

## 2.9 What Handfast does not do

It does not replace LangGraph, ADK, A2A or MCP. It does not train models, scan for bad words as its main defence, sandbox code, issue company identities or settle who pays. It has a place to plug those in.
