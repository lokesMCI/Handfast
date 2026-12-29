# How to load breakage-suite.json

The top-level key `format` in the file describes every field. This page lists where the file is simpler than the [gate rules](../03-gate-rules.md), so that a test loader can bridge the gap without bending the rules.

## Which field to test against

| Field | Meaning |
|---|---|
| `expect` | What a sensible person would want |
| `rules_give` | What the version 2 rules answer. **The build must match this one** |
| `reasons` | Rules that did not say allow. Report differences, do not fail on them |

They differ in 22 of 466 decisions, listed in `check.mismatch_steps`. Never change `rules_give` to make a test pass. If the rules and the file disagree, stop and report it.

188 cases have steps that can run. 14 have `sim: false` and were judged by reading. They need a live or hand-written test later.

## What the loader has to translate

| In the file | In the SDK |
|---|---|
| Bare numbers for amounts | Decimal string, currency `EUR` added by the loader |
| `dest` on a call | The resolved destination. Treat the tool as `egress: true` for that call |
| `integrity`, `readers` on a step | Given labels. The adapter's own labelling is tested separately |
| `undo: true` | The manifest names a tested undo |
| `undo: false` with `R2` | Counts as R3 |
| `holder`, `audience` as plain names | Fixed test keys, one for each name |
| `step` | The step key. If it is missing, use a new one for each call |
| `advance` | Move a fake clock. Never sleep |
| `fault: status` or `ledger` | Make the status service or the budget store unreachable |
| `raw` | An action that never reaches the gate. Expected answer: `unseen` |
| `public: true` on a tool | It writes to an open audience |
| Missing `max_calls` | The default of 10. No case depends on the difference |

## What the rule model did not have

- A separate question limit for each outside source (X-04). Turn that limit off when loading the suite, and test it in its own tests.
- Batch cards, so B-16 pauses after five questions.
- Standing budgets above the task, code selectors and stored undo rights.
- Real signatures, real clocks and real labels.

`spec/working/rule-model-throwaway.py`, now only in the git history, is that model. It is useful as a second opinion: feed random cases to both and look at every difference. It is not a base for the SDK, and where it differs from the gate rules, the gate rules win.
