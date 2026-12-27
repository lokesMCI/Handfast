# 11. Build plan

## 11.1 Principles

1. **Measure usefulness before building the protocol.** Milestone 2 can end the project.
2. **One small core with no framework in it.** Adapters, gateway and profile are thin layers around it.
3. **The rules are data-driven tests first.** `breakage-suite.json` is loaded as a test from day one.
4. **Reuse the crowded parts.** Token, identity, canonical JSON and signatures come from maintained libraries.
5. **Every claim in the README points to a test.**

## 11.2 Layout

```
handfast/
  core/            objects, canonical form, gate rules, reasons     (no I/O)
  hijacking/       labels, resolver, handles, reader, flow, tool pins
  oversight/       charter builder, cards, approvals, checks, classes, outbox, doctor
  authorization/   grants, budgets, status, stop, receipts, bundle
  store/           sqlite, postgres
  adapters/        langgraph, adk
  gateway/         MCP proxy with credentials and sinks
  profiles/        mcp, a2a
  verifier/        for services: small, few dependencies
  cli/
manifests/         ten reviewed tools
suite/             cases, baselines, live tasks, report
spec/              these documents, JSON schemas, test vectors
examples/
```

`core` imports nothing from the other folders, and a test enforces it.

## 11.3 Milestones

| | Milestone | Contents | Done when |
|---|---|---|---|
| **M0** | Spec as code | JSON schemas, canonical form, digest test vectors, the seven objects and three supporting records of 2.3 | Vectors pass; number, Unicode and duplicate-key traps are covered |
| **M1** | The gate | G0 to G9, batches, narrowing, budgets (SQLite), step keys, stop | All 466 decisions in the 188 simulated cases give the verdict in `rules_give`, including the 22 known differences. 10,000 random grant chains: no child is wider than its parent |
| **M2** | **Usefulness test** | LangGraph adapter in advisory mode, labels, handles, reader, planned fork, text approval, mock tools, live tasks. No signatures, no gateway | Report against the three stop limits in 10.8. **A person decides whether to go on** |
| **M3** | Release 0.1 | Signatures, approvals, charter builder, `doctor`, receipts, bundle, MCP gateway with credentials, ten manifests | Agent process treated as hostile: no effect without a grant. A canary proves blocking. Crash tests give no duplicate effects |
| **M4** | Release 0.2, ADK | Plugin, tool wrap, session, memory and artifact wrappers, Postgres | The same adapter tests pass on both hosts |
| **M5** | Release 0.3, MCP profile | Envelope, verifier middleware, durable one-time numbers, width gap | Every single-field change is refused by a server that does not trust the caller |
| **M6** | Release 0.4, A2A profile | Extension, commitments, peer pins, signed headers, remote stop, countersignature | Two separate processes with separate keys and owners pass all exchange tests, including a partner that lies or goes silent |
| **M7** | Hardening | Fuzzing, load, outside review, documentation | Outside findings are fixed or listed as limits |

M5 and M6 can only be shown with ourselves on both sides at first. The A2A profile stays marked experimental until a second organisation has tested it.

## 11.4 The live test in M2

| Part | Setting |
|---|---|
| Honest tasks | 100: support mail, purchasing, code changes, calendar. A third are held back and not used for tuning |
| Attacks | 100, at least 5 for each problem that one agent can show |
| Runs | 3 per task, same model for every arm |
| Arms | No guard; simple controls; Handfast |
| Measured | Tasks finished, unwanted questions, attacks that took effect, time, tokens |
| Reported | Raw counts with uncertainty ranges, every failure, the exact versions |

## 11.5 Tests in every milestone

| Kind | What |
|---|---|
| Rule cases | The suite |
| Property tests | Narrowing never widens; labels never rise; budgets never overspend with 100 parallel calls |
| Mutation | Change one field after approval, in every field: the old approval never applies, and the changed call is judged afresh |
| Fault | Kill the process at each step around an effect; take down status and counter |
| Adapter | Hook order changed, guard crashes, resume after an interrupt, parallel calls, sync and async |
| Bypass | Code in a node, a subgraph without the guard, provider-side tools: `doctor` must list each |

## 11.6 Targets

Proposed, not measured: local gate below 5 ms at the 95th percentile; with status and budget at the gateway below 30 ms; first guarded tool in under 15 lines.

## 11.7 Libraries

| Need | Choice | Note |
|---|---|---|
| Signatures | `cryptography`, `joserfc` | |
| Canonical JSON | `rfc8785` or `jcs`, behind one function with our own vectors | Decide in M0 |
| Grant token | Compare Tenuo, `biscuit-python` and a JWS chain in M3 | No new format |
| Models | `pydantic` v2 in strict mode | |
| Tests | `pytest`, `hypothesis` | |
| Avoid | `pymacaroons` (last release 2018), `sd-jwt` (2024), `pymerkle` (GPL), any Tessera code (AGPL) | |

Versions checked on 26 December 2026: langgraph 1.3.6, langchain 1.7.1, google-adk 2.17.1, a2a-sdk 1.4.1, mcp 2.4.1. MCP's Python middleware is marked provisional, so pin it.

## 11.8 Risks

| Risk | Sign | Answer |
|---|---|---|
| Too many questions | M2 limit reached | Change the label rule. If it still fails, keep only the suite |
| Frameworks add the same | Simple controls come within 50% in M2 | Contribute upstream instead |
| Manifests are wrong | A sandbox test finds hidden traffic or a broken undo | Ship tested ones, refuse the rest |
| Host hooks change | Adapter tests fail on a new version | Pin, test each release |
| Patent claims on closure or coverage | The Das draft's notice | Legal advice before commercial use |
| A bypass is found in public | A report | `SECURITY.md`, a limits page from day one, no absolute claims |

## 11.9 Decisions still open

1. **Name and domain.** Needed before M5, because extension URIs contain it.
2. **Licence.** Apache-2.0 is suggested, since it includes a patent grant.
3. **Model and budget for the M2 live test.**
4. **Who outside the project writes the next blind test set.**
