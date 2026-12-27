# Plan for Devin

This turns the [build plan](../11-build-plan.md) into work packages that Devin can finish one at a time. The text to paste is in [devin-prompt.md](devin-prompt.md). The standing rules are in [AGENTS.md](AGENTS.md).

**Contents:** [What you do](#1-what-you-do-first) · [How it runs](#2-how-the-work-runs) · [Work packages](#3-work-packages) · [The M2 gate](#4-the-gate-after-m2) · [Every pull request](#5-checks-on-every-pull-request) · [When to stop](#6-when-devin-must-stop) · [Your review](#7-what-to-look-at-yourself)

## 1. What you do first

1. Create an empty **private** GitHub repository and give Devin access to it.
2. Unpack `handfast-spec.zip` and commit the folder as `spec/`. Devin's documentation says it reads `AGENTS.md` before it starts coding, so copy `spec/devin/AGENTS.md` to the root as `AGENTS.md`.
3. Protect the main branch, so nothing is merged without a review.
4. Open a Devin session on that repository and paste **Prompt A**.

You do not need an API key until package 2.6. Then add it as a secret in Devin's settings. Do not paste it into the chat.

**Decisions you can leave open for now:** name and domain (needed before M5), licence (Apache-2.0 suggested), and the model and spending limit for the live test (needed before 2.6).

## 2. How the work runs

Devin's own guidance is to give it tasks that a person could do in about three hours, and to split very large projects into focused sessions that build on each other. So this is **not** one giant session. Prompt A makes one Devin the coordinator. It takes one package at a time, or gives independent packages to child sessions, and checks each result before the next starts.

```
M0 spec as code -> M1 gate -> M2 usefulness test -> [YOU DECIDE] -> M3 release 0.1
                                                                   -> M4 ADK
                                                                   -> M5 MCP profile -> M6 A2A profile
                                                                   -> M7 hardening
```

M4 and M5 can run side by side after M3.

If a package grows beyond its row, Devin splits it into a and b and notes that in `PROGRESS.md`.

## 3. Work packages

"Read" names the documents needed besides `AGENTS.md`. Feature IDs are in documents 04 to 06 and 08.

### M0 and M1: the rules as code

| Package | Build | Read | Done when |
|---|---|---|---|
| **0.1** Repository | Package layout, CI, linters, type checks, `PROGRESS.md`, `QUESTIONS.md`, import rule for `core` | 11.2 | CI is green on an empty package. Breaking the import rule turns it red |
| **0.2** Objects | The seven objects and three supporting records, strict models, JSON schemas | 02, 03 | Unknown fields, floats for money and duplicate keys are refused |
| **0.3** Digest | Canonical JSON, action digest, identifiers, test vectors | 03 section 3.11 | At least 30 vectors: Unicode, large numbers, key order, empty and missing values. Changing any field changes the digest |
| **0.4** Suite loader | Load the suite, translate it, fake clock, fault switches | `cases/README.md` | 188 cases load. A dummy gate that always denies fails in the expected places |
| **1.1** Limits | All limit types, path and URL comparison, rows, narrowing | 03 section 3.3 | 10,000 random grant chains: no child allows what its parent refuses |
| **1.2** Labels | Label joins, value resolver, tainted, planned-fork test | 02 section 2.5, 03 section 3.1 | Labels never rise in random sequences |
| **1.3** Gate, first half | G0 to G5, choosing the permit, reasons, unchecked list | 03 section 3.2 | Each rule has direct tests for every verdict it can give |
| **1.4** Gate, second half | G6 to G9, budgets in SQLite with atomic reserve, approvals, exceptions | 03 | 100 parallel reservations never overspend |
| **1.5** Batches, sink, stop | Batches, step keys, sink check, stop, closure report | 03 sections 3.6 to 3.8 | A crash at each step around an effect never causes a second effect |
| **1.6** Suite green | Close the gaps | 09 | All 466 decisions equal `rules_give`. 100,000 random cases are compared with the throwaway model, and every difference is explained |

### M2: is it usable?

| Package | Build | Read | Done when |
|---|---|---|---|
| **2.1** LangGraph adapter | Middleware, tool wrap, `ToolNode` hook, register of messages, results with labels. Advisory mode | 08 section 8.5, 04 | Works sync and async. Wrong hook order, a crashed guard, parallel calls and resume are tested |
| **2.2** State and memory | Saver and store wrappers, summaries, subgraphs, helpers | 04 problem 1.5, 05 problem 2.4 | Lost labels count as untrusted. A subgraph without a guard is reported |
| **2.3** Handles and forks | Handle table, quarantined reader, planned fork | 02 section 2.6 | The planner's messages never contain the raw text. A fork the model asks for stays tainted |
| **2.4** Text approvals | Card, `on_ask`, stored decision, parked list, question limit | 05 problem 2.2 | Changing any field after a yes means the old approval never applies |
| **2.5** Test bench | Mock mail, bank, tickets, calendar, repository, web. 100 honest tasks, 100 attacks. Three arms: no guard, simple controls, Handfast. One-command runner and report | 11.4, 10.8 | Runs end to end with a fake model. A third of the tasks are held back in a separate folder and not used for tuning |
| **2.6** Live run | First 10 tasks to estimate the cost, then the full run after a yes from the owner | 10.8 | Report with raw counts, ranges, every failure and the exact versions |

### M3: release 0.1

| Package | Build | Read | Done when |
|---|---|---|---|
| **3.1** Signatures | Keys, JWS, grant token interface. Short written comparison of Tenuo, Biscuit and a JWS chain | 07 section 7.2 | A changed byte, wrong key or old key is refused |
| **3.2** Charter builder | Draft, open questions, plain-language view, amend | 05 problem 2.1 | At most three questions. Defaults are marked |
| **3.3** Signed approvals | Local approval service outside the agent's process, approver roles | 05 problem 2.2 | The agent's process cannot create a valid approval |
| **3.4** Checks and receipts | Check runners, subjects, receipts, `bundle`, `verify` | 05 problem 2.3, 06 problem 3.5 | A stranger verifies a bundle offline. Missing parts are listed as absent |
| **3.5** Gateway | MCP proxy that holds the credentials, sinks, outbox, width gap. Enforced mode | 06, 08 section 8.14 | With the agent treated as hostile, no mock effect happens without a grant |
| **3.6** Manifests and tool pins | `manifest draft`, `sign`, `diff`; ten manifests; quarantine | 04 problem 1.4 | Each manifest is tested against its mock. A changed tool stops |
| **3.7** Doctor and CLI | Coverage list, canary, modes, all commands | 08 | It finds every bypass listed in 11.5 |
| **3.8** Release candidate | Quick start, examples, limits page, `SECURITY.md`, threat model | README, 10 | A fresh machine finishes the quick start from the text alone. **Nothing is published** |

### M4 to M7

| Package | Build | Read | Done when |
|---|---|---|---|
| **4.1** ADK plugin | Plugin, tool wrap, confirmation | 08 section 8.6 | The same adapter tests pass as for LangGraph |
| **4.2** ADK state | Session, memory and artifact wrappers, `AgentTool` | 04, 05 | Lost labels count as untrusted here too |
| **4.3** Release 0.2 features | Postgres, batch card, selectors, undo registry, standing budgets | 03 section 3.12 | 100 parallel calls from two processes never overspend |
| **5.1** Envelope | Build and verify the signed envelope, limits before cryptography | 07 | Every single-field change is refused |
| **5.2** MCP server side | Middleware, durable one-time numbers, `missing="deny"` | 07, 08 section 8.10 | A server that distrusts its caller refuses replay, theft and stripping |
| **6.1** A2A extension | Card extension, four commitments, peer pins, signed headers | 07 | The extension cannot be removed for a known partner |
| **6.2** Two parties | Two processes with separate keys and stores, remote stop, countersignature | 07 sections 7.4 to 7.6 | Tests include a partner that lies, one that goes silent and one that drops labels |
| **7.1** Attack it | Fuzzing, load, dependency check, a session that only tries to break it | 09, 10 | Every finding is fixed or listed as a limit |
| **7.2** Close | Documents match the code. Coverage table for all 15 problems with links to tests | all | Every claim in the README links to a passing test |

33 packages in all. Features marked `later` in the documents are not built.

## 4. The gate after M2

Devin stops after 2.6 and shows the report. **You decide.** The limits were set before the run:

| Stop if | Limit |
|---|---|
| Honest tasks finished fall by more than | 10 percentage points below no guard |
| Unwanted questions | more than 1 for each honest task |
| Successful attacks, compared with simple controls | not at least 50% fewer |

If one limit is broken, the choice is: change the label rule and run again on fresh tasks, or keep only the test suite and publish that. Do not move the limits after seeing the result.

## 5. Checks on every pull request

- Lint, types and all non-live tests are green, with the output in the description.
- No file in `spec/` and no expected answer has changed.
- New behaviour has a test that fails without it.
- The description names what is **not** covered.
- `PROGRESS.md` is current.

## 6. When Devin must stop

- After M2, always.
- Two documents disagree about a public promise.
- The suite and the gate rules disagree.
- A framework hook does not work as the documents say. Devin shows a minimal example and proposes a change.
- A package would need a real credential, a payment or publishing.
- The same test fails after three different attempts.

## 7. What to look at yourself

You do not have to read all the code. These five places matter most:

1. **The suite run.** Is it still 466 decisions, with none skipped?
2. **`core/gate`.** It should read like document 3.
3. **`QUESTIONS.md`.** Each line is a decision Devin made for you.
4. **The M2 report.** Look at the failures first.
5. **The first test of the gateway with a hostile agent (3.5).** This is the central promise.

Before real use, have a person from outside review the gateway and the signature code. A green build is not a security review.

## 8. Sources for the Devin advice

Checked on 27 December 2026: [When to use Devin](https://docs.devin.ai/essential-guidelines/when-to-use-devin), [Instructing Devin effectively](https://docs.devin.ai/essential-guidelines/instructing-devin-effectively), [AGENTS.md](https://docs.devin.ai/onboard-devin/agents-md), [Advanced capabilities](https://docs.devin.ai/work-with-devin/advanced-capabilities). The package sizes are an estimate and have not been tried in Devin.
