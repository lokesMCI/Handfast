# Progress

Checks at the last update: `ruff` clean, `mypy --strict` clean on `src/handfast`, 274 tests pass,
suite 466/466 decisions equal to `rules_give`.

| Milestone | State | What is there | What is thin or missing |
|---|---|---|---|
| M0 | done | Strict values, canonical digest, objects, suite loader | - |
| M1 | done | Gate G0-G9, Guard, budgets, batches, stop, narrowing, SQLite store | 5 reason-only differences from the paper model (QUESTIONS.md 1). No property tests with `hypothesis` yet |
| M2 | mostly | LangGraph middleware (sync and async), tool wrap, store wrapper, handles, reader, forks, scripted comparison | Checkpoint saver is only registered, not wrapped. No live-model run (package 2.6). The 3-arm bench is the scripted `examples/compare.py`, not a statistical one |
| M3 | mostly | JWS signatures, signed charter and approvals, cards, bundle and verify, doctor, gateway with credentials, manifests, CLI | Gateway is in-process (no HTTP server). No crash-injection test of the gateway beyond the single-step record. Grant token is a JWS chain; Tenuo and Biscuit were not compared |
| M4 | mostly | ADK plugin, tool wrap, session wrapper, signed confirmation | Not tested with ADK workflows, agent-as-tool or live streaming |
| M5 | partly | Envelope, verifier, MCP server middleware | Tested by calling the middleware, not through a running MCP server and client. No client-side helper beyond `client_meta`. Duties are carried, not enforced |
| M6 | experimental | A2A server plugin and agent extension | One process only. No commitments, peer pins, remote stop or countersignature |

Not done at all: Postgres store, WebAuthn approvals, OpenTelemetry export, hardening review, publishing.
