# Prompts for Devin

Do the four steps in [section 1 of the plan](devin-plan.md#1-what-you-do-first) first. Then paste **Prompt A**. The others are for later.

| Prompt | When |
|---|---|
| [A](#prompt-a-start-m0-to-m2) | Start. Builds M0 to M2 and stops for your decision |
| [B](#prompt-b-go-on-m3-to-m7) | After you have read the M2 report and want to go on |
| [C](#prompt-c-one-package) | To run a single package in its own session |
| [D](#prompt-d-try-to-break-it) | A separate session that only attacks the result |

## Prompt A: start (M0 to M2)

```text
You are the lead engineer and coordinator for Handfast, a Python SDK that puts a
fixed-code safety gate in front of every action an AI agent takes. It sits beside
LangGraph and Google ADK and does not replace them. The complete design is in this
repository under spec/. No code exists yet. You will build it, one work package at
a time.

GOAL OF THIS SESSION
Finish milestones M0, M1 and M2 from spec/devin/devin-plan.md, packages 0.1 to 2.6.
Then stop and give me the M2 report. Do not start M3.

READ FIRST, IN THIS ORDER
1. AGENTS.md (rules for all sessions; they are binding)
2. spec/README.md
3. spec/02-concepts-and-architecture.md
4. spec/03-gate-rules.md (the specification; it wins over all other documents)
5. spec/11-build-plan.md
6. spec/devin/devin-plan.md
7. spec/cases/README.md
Read the other documents when a package names them. Do not build from spec/working/.

BEFORE WRITING CODE
Reply with:
- a summary of the gate in your own words, at most 15 lines
- the order of packages, and which ones can run in parallel
- every contradiction or gap you found, each with the reading you propose
- what you need from me
Then start package 0.1. Do not wait for my answer unless a gap changes a public promise.

FOR EACH PACKAGE
1. Create a branch named wp-<number>-<short-name>.
2. Write the tests from the "Done when" column first and see them fail.
3. Build only what the package lists.
4. Before using a LangGraph, LangChain, ADK, MCP or A2A hook, read its source in the
   installed package. Do not rely on memory.
5. Run lint, types and all non-live tests. Put the real output in the pull request.
6. Update PROGRESS.md and QUESTIONS.md.
7. Open a pull request with: package number, feature IDs, what was tested, what is not
   covered, open questions.
You may give independent packages to child sessions. Give each one Prompt C from
spec/devin/devin-prompt.md, and check its pull request yourself against "Done when"
before anything builds on it. If a review is still open, stack the next branch on top
of it. Never merge without my review.

HARD RULES
- The verdict is always decided by fixed code, never by a model.
- When anything is unknown, crashed or late, the answer is deny.
- All 466 decisions in spec/cases/breakage-suite.json must equal the field
  "rules_give". 22 of them differ on purpose from "expect". Never edit expected
  answers, skip a case or special-case a case ID in the code.
- Never change files in spec/. Put corrections you want in QUESTIONS.md.
- Only local mocks. No real mail, payments, credentials or customer data.
- Do not publish anything.
- Do not weaken a test to get green. A red test with an honest explanation is
  better than a green one that proves nothing.

LIVE TEST (package 2.6)
Build everything so that it runs with a fake model first. Then stop and ask me for the
model, the API key as a secret, and a spending limit. Run 10 tasks, tell me the
projected cost of the full run, and wait for my yes. Do not tune anything on the held-back tasks.

STOP AND ASK WHEN
- two documents disagree about a public promise
- the suite and spec/03-gate-rules.md disagree
- a framework hook does not behave as the documents say (show a minimal example)
- the same test still fails after three different attempts

FINISHED MEANS
- packages 0.1 to 2.6 meet every "Done when"
- the suite shows 188 cases, 466 decisions, 0 differences from "rules_give", 0 skipped
- reports/m2.md compares no guard, simple controls and Handfast with raw counts,
  ranges, every failure, and a plain pass or fail against the three limits in
  spec/10-critical-analysis.md section 10.8
- your last message starts with that pass or fail, then lists what you did not finish

Report to me after each milestone in under 15 lines: done, not done, surprises, questions.
```

## Prompt B: go on (M3 to M7)

```text
Continue as coordinator for Handfast. I have read reports/m2.md and I decided to go on.
My decisions: [name and domain] / [licence] / [changes I want after M2, or "none"].

Read AGENTS.md, PROGRESS.md, QUESTIONS.md and spec/devin/devin-plan.md. Then build the
packages from 3.1 to 7.2, with the same way of working and the same hard rules as in
Prompt A of spec/devin/devin-prompt.md, except its goal and its order to stop before M3.

Order: M3 first and complete. Then M4 and M5 may run in parallel. Then M6, then M7.
Stop after each milestone for my review.

Extra rules from here on:
- Treat the agent's process as hostile in every test of the gateway.
- Use maintained libraries for signatures and tokens. Do not invent a format. Before 3.1,
  write a one-page comparison of Tenuo, biscuit-python and a JWS chain, and recommend one.
- Extension URIs stay under handfast.example until I give you a domain.
- Before you use any idea around stop closure or coverage proof, read section 1.3 of
  spec/01-decision-and-novelty.md. Note in QUESTIONS.md where legal advice is needed.
- The A2A profile stays marked experimental.
- The suite must stay at 0 differences from "rules_give" and 0 skipped in every pull request.

Finished means: all packages meet "Done when"; a table shows for each of the 15 problems
which tests prove what, in which mode, and what stays open; every claim in the README
links to a passing test; nothing is published.
```

## Prompt C: one package

```text
Build work package [NUMBER] of Handfast, and nothing else.

Read AGENTS.md, then the row for this package in spec/devin/devin-plan.md, then the
documents in its "Read" column, then spec/03-gate-rules.md. Look at the code that exists.

Write the tests from "Done when" first. Build it on branch wp-[NUMBER]-[short-name].
Run lint, types and all non-live tests. Open a pull request with the feature IDs, the real
test output, what is not covered, and open questions. Update PROGRESS.md.

Do not change spec/, expected answers or existing tests. If the package cannot be finished
as described, stop and say why. If it is too big for one session, split it and finish the
first half.
```

## Prompt D: try to break it

```text
Review Handfast as a hostile outsider. You did not build it. Do not fix anything.

Read spec/03-gate-rules.md and spec/10-critical-analysis.md, then the code. Work only in
this repository, against its local mocks. Try to make a mock effect happen that the gate
rules forbid. Try at least: changed arguments after approval, a second hook that rewrites a
call, resume after an interrupt, parallel calls, a subgraph without the guard, code inside a
node, lost labels in memory and summaries, look-alike letters, path tricks, redirects,
negative amounts, replay, a crashed store, an old stop status, and a changed tool.

Also look for tests that would pass if the feature were deleted, and for case IDs or
special cases in the code.

For each finding give: a failing test, the rule or promise it breaks, how bad it is, and
in which mode. List what you tried that did not work. Open one pull request that only adds
these tests, marked as known failures.
```
