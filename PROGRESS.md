# Progress

Checks at the last update: `ruff` clean, `mypy --strict` clean on `src/handfast`, 345 tests pass,
suite 466/466 decisions equal to `rules_give`.

| Milestone | State | What is there | What is thin or missing |
|---|---|---|---|
| M0 | done | Strict values, canonical digest, objects, suite loader | - |
| M1 | done | Gate G0-G9, Guard, budgets, batches, stop, narrowing, SQLite store | 5 reason-only differences from the paper model (QUESTIONS.md 1). No property tests with `hypothesis` yet |
| M2 | mostly | LangGraph middleware (sync and async), tool wrap, store wrapper, handles, reader, forks, scripted comparison | Checkpoint saver is only registered, not wrapped. No live-model run (package 2.6). The 3-arm bench is the scripted `examples/compare.py`, not a statistical one. `examples/beyond_middleware.py` compares with the frameworks' own guardrails on |
| M3 | mostly | JWS signatures, signed charter and approvals, cards, bundle and verify, doctor, gateway with credentials, manifests, CLI | Gateway is in-process (no HTTP server). No crash-injection test of the gateway beyond the single-step record. Grant token is a JWS chain; Tenuo and Biscuit were not compared |
| M4 | mostly | ADK plugin, tool wrap, session wrapper, signed confirmation | Agent-as-tool is tested with the one-line plugin only. Not tested with ADK workflows or live streaming |
| M5 | partly | Envelope, verifier, MCP server middleware | Tested between a real MCP client and server in one process (`examples/protocol_mcp.py`), not over a network. The verifier judges the origin labels in the envelope (G4 and the origin part of G8), not the readers (G5). The one-line client plugin signs calls with development keys; the LangGraph and ADK plugins do not sign yet. No capability negotiation. Duties are carried, not enforced |
| M6 | experimental | A2A server and client plugins, message hash, agent extension. Tested between a real client and server, with and without streaming | In memory, not over a network. No commitments, peer pins, remote stop or countersignature. Push addresses for existing tasks are refused |
| One-line plugins | done | `handfast.langgraph`, `handfast.adk`, `handfast.mcp`, `handfast.a2a`: plain rules, one guard per conversation, the framework's own pause for questions (`tests/test_plug.py`) | In ADK each call of a turn is judged alone. Answers through the framework are not signed. No live-model run |

Not done at all: Postgres store, WebAuthn approvals, OpenTelemetry export, hardening review. The package is built and published by
`.github/workflows/release.yml`, started by hand.
