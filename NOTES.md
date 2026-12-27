# Working notes (builder's scratch; fold into QUESTIONS.md / PROGRESS.md, delete before final PR)

User ask (overrides Prompt A stop-at-M2): build whole codebase end to end, README, tests, examples comparing
plain LangGraph vs plain Google ADK vs Handfast SDK. No live model run without user's yes (fake model only).
Stacked PR per milestone, never merge. Never edit spec/. uv installed via pip; `uv sync --all-extras` done.
Branch 1: devin/<ts>-m0-m1-core.

## Gate semantics (spec 03 wins; throwaway model spec/working/rule-model-throwaway.py reproduces all 466 rules_give)
- labels: per arg = handle label or context label; allj = join(context, all arg labels); taint = allj untrusted
  OR a permit tainted_value is used (spec: compute up front).
- G0: None arg / unknown arg (not in manifest roles) / suite `extra` -> deny. Per link: if candidates exist and ALL
  miss a limited arg (after defaults) -> G0 deny, stop walking chain (not "full"). Negative sum_max/draws amount -> deny.
- no manifest -> deny G2. changed tool -> deny G2.
- class: manifest class; effect_when (under/in on arg) overrides; R2 w/o undo or undo expired -> R3.
- G1: any link stopped/expired -> deny; holder != agent or audience != last link audience -> deny;
  status fault: hold if R2/R3 or lease age > 300.
- G3: prohibit -> deny; prohibit_under any string value -> deny. Per link pick permit covering: every arg either
  limited&passes, or unlimited & role content; rows match. None -> "outside": ask if clean, deny+park if tainted; stop walk.
  Spec 3.2.1: several cover -> least strict result, lowest index on tie (model: first). Greedy per link.
- G4 (full only): control arg skipped if listed (eq/in) in ROOT permit and not tainted value. Any link's limit open -> ask.
  Else closed = leaf limit not any/open; default fill = untrusted if R0/R1 or (R2 & closed) else operator;
  need = max fill over links; label < need -> ask. Tainted + tool in an exclusive group -> ask.
- G6 (full): draws of chosen permits + all root permits of tool: used+val > budget -> out(ask/deny-park).
  per link: max_calls (default 10; model only if explicit), sum_max. ledger fault: hold for R2/R3.
  Commit only on final allow: draws (chosen permits), calls, sums per (link, permit).
- G7: checks = chosen permits + all root permits for tool + manifest. proven but task touched a subject path -> unobserved.
  failed -> deny; unobserved -> hold for R2/R3, allow+record for R0/R1. touched = string control args of allowed non-R0 calls.
- G8 (full): best = narrowest link with clean=True (else root); exact = all control args eq in best & not tainted values.
  unpinned ref -> ask. unattended ok = all chosen permits unattended and (not taint or exact) and not(opaque and not sandboxed).
  R3 and not ok -> ask. Not full and R3 -> ask. Any open limit -> ask.
- G5: dest None and egress -> deny. If R2/R3 or dest given: readers of allj must include dest, else:
  ask if (full, tool not public, dest fixed by clean eq constant of root permit) else out(ask clean / deny-park tainted).
- step replay: same step key + same digest, no deny -> allow (first receipt). R3 same fingerprint under new step -> G8 ask "again".
- approval: unused, unexpired, same digest+step: clears listed ask reasons only. approve denied if by agent, nothing asked,
  or approver not named in charter.approvers[tool]. ttl 600. clears = requested ∩ asked rules.
- G9: verdict ask -> asks+1; over max_asks -> hold + G9. Per-source limit off in suite.
- batch: judge all on one copy; if strictest != allow nothing is counted; batch verdict = strictest.
- spawn: deny if parent stopped/expired (G1) or frozen by stop; child permit needs parent permit of same tool with every
  child arg limited in parent & narrower, child has all parent's args; max_calls/sum_max <= parent; unattended only if parent;
  fill not lower; checks inherited. child exp=min; clean = parent ctx not untrusted at spawn; child ctx inherits.
- stop(branch): link stopped; freeze (parent id, tools) for re-grant.
- mem_read with labels:false -> untrusted, readers=channel or [owner]; session by code -> clean; by model keeps taint.
- suite loader: numbers -> decimal strings, manifest units EUR; call w/o `step` gets new key unless identical retry of pending ask.
## Design choices to record in QUESTIONS.md
- money unit: manifest `units` {arg: "EUR"}; budgets "500.00 EUR"; budgeted arg without unit -> G0 deny.
- unattended condition 1 (count,total,expiry) enforced at Charter.sign, not in gate (suite cases lack them).
- readers match destination by exact or whole-part prefix (bank:acme covers bank:acme:obj).
- one stacked PR per milestone instead of per package.

## Status log
- M0+M1 done: core/{values,canonical,labels,limits,objects,gate,grants,state}.py, guard.py (Guard: check_call, check_batch,
  approve, approve_parked, delegate/spawn, stop/report, begin/finish/run, observe/observe_output/handle/resolve/remember/
  recall/session, check decorator, observe_tool/tool_changed, set_fault, receipts, doctor->oversight.doctor.diagnose (TODO)),
  store/base.py (MemoryStore, SqliteStore; postgres stub refuses), oversight/cards.py, suite.py (World, run_case).
- Suite: 466/466 vs rules_give, 5 reason-only diffs. Loader uses strict_again=False (the "again?" R3 rule only applies
  to host-provided step keys; with strict_again=True C2.4-03 steps 1,3 differ) -> QUESTIONS.md.
- Tests: tests/core/test_core.py, tests/test_guard.py, tests/suite/test_suite.py.
- Result.message is the only model-visible text (fixed strings). Guard.run(tool,args,fn) = check+begin+fn+finish.
- Manifest.destination: None | "arg:<name>" | constant. Manifest dict form: {"args":{name:role},"class":"R3",...}.
- Committed 7899aa4 on local branch devin/*-m0-m1-core (not pushed yet). ruff line-length 120. ruff+mypy+pytest(234) green.
- Next: M2 LangGraph adapter (read installed source in .venv first: langchain/agents/middleware/types.py wrap_tool_call).
- M2 in progress: src/handfast/adapters/langgraph.py (HandfastMiddleware after_model batch + wrap_tool_call/awrap, guard_tools,
  wrap_store, wrap_saver), src/handfast/bench/fake.py (ScriptedModel, calls()), tests/adapters/test_langgraph.py (7 tests).
  Guard.begin() now allows a replay result if no Sent row exists (batch judged in after_model, started in wrap_tool_call).
  Gotcha: tainted context + R3 + amount limited by max (not eq) => G8 ask even if unattended (spec "exact" rule). Tests/examples
  must expect ask -> guard.approve("alice") -> retry same step, or use eq limits / a clean guard.session().
- Still TODO in M2: hijacking/ (QuarantinedReader, Money, guard.fork), oversight charter builder (Charter.draft/sign/explain),
  bench report (3 arms: plain framework vs Handfast) -> fold into examples/. Then M3..M6, README, examples, PROGRESS.md, QUESTIONS.md,
  push branch + PR (git_create_pr tool; fetch_pr_template first), blueprint update, final message with repo link.
- Done+committed: oversight/{signing.py (Signer, Trust, verify; alg Ed25519 via joserfc), charter.py (Charter subclass w/ draft, Draft),
  receipts.py (bundle, write_bundle, verify_bundle), cards.py (Card.sign), doctor.py}, hijacking/{reader.py, fork.py},
  Guard(trust=...), guard.approve(signed=token), guard.fork(step, permits). tests/test_oversight.py. 247 tests green.
- Gotchas: manifest egress defaults True => needs "destination" ("arg:payee") or "egress": False, else G5 deny. R2/R3 ask via G8 unless unattended+exact.
- Remaining: ADK adapter, gateway, 10 manifests (src/handfast/manifests/*.yaml), CLI, verifier+profiles(mcp,a2a), examples, README, PROGRESS/QUESTIONS, PR.
- Done+committed M4: adapters/adk.py (HandfastPlugin, guard_tools, wrap_session_service), bench/fake_adk.py (ScriptedLlm, run_adk),
  tests/adapters/test_adk.py. guard.started(tool,args) used by both guard_tools. 253 tests.
- IN PROGRESS (M3/M5/M6): authorization/tokens.py (issue_grant, check_chain; JWS chain, grant embedded as JSON string because floats),
  profiles/envelope.py (seal, URI, MCP_KEY), verifier/__init__.py (Verifier.check(token, tool, args) -> Outcome), gateway/__init__.py
  (Gateway: credentials + sinks, exactly once per step, receipts writer="gateway"), profiles/mcp.py (HandfastServerMiddleware(MethodMiddleware).on_call_tool
  -> CallToolResult(isError) on refusal; params.meta is pydantic extra=allow; types from mcp_types), profiles/a2a.py (agent_extension, HandfastServerPlugin(ServerPlugin)
  wrap_server_call; request.payload.metadata[URI]; raise a2a.utils.errors.InvalidRequestError), tests/test_protocol.py.
- Done+committed: authorization/tokens.py, profiles/{envelope,mcp,a2a}.py, verifier/__init__.py, gateway/__init__.py, tests/test_protocol.py. 259 tests.
  Gotcha: same R3 action again under a new host step key => G8 ask ("again?"); tests use different amounts per step.
- Remaining: 10 manifests (src/handfast/manifests/*.yaml) + load test, CLI (init, doctor, manifest draft/diff, parked, stop, bundle, verify),
  examples/ (3-arm comparison: plain LangGraph, plain ADK, Handfast on each + custom SDK only), README rewrite, PROGRESS.md, QUESTIONS.md,
  delete NOTES.md, push + PR, blueprint update, final message.
- Written (uncommitted until this line's commit): manifests/*.yaml (11 files, 9 families incl. web.fetch+web.search = ten tools families),
  src/handfast/manifests.py (builtin_manifests), src/handfast/cli/main.py (init, doctor, manifest draft/diff, parked, stop, bundle, verify, suite),
  tests/test_cli.py. `uv run handfast suite` prints 466/466.
- Remaining: examples/ + README + PROGRESS.md + QUESTIONS.md, delete NOTES.md, push + PR, blueprint update, final message.
