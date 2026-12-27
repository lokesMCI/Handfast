# Research A: integration surfaces (checked 26 Dec 2026)

Method: static reading of the published wheels (nothing was run) and of specs. Versions: langgraph 1.3.6, langgraph-prebuilt 1.2.0, langgraph-checkpoint 4.4.2, langchain 1.7.1, langchain-core 1.9.7, google-adk 2.17.1, a2a-sdk 1.4.1, mcp 2.4.1 (types in the separate `mcp-types` 2.4.1), openai-agents 0.30.0, agent-framework-core 1.29.0, claude-agent-sdk 0.2.205. `[inferred]` = follows from the code, not tested. `[docs]` = from documentation only.

Path roots: LC=`langchain/agents/`, LG=`langgraph/`, TN=`langgraph/prebuilt/tool_node.py`, ADK=`google/adk/`, A2A=`a2a/`, MCP=`mcp/`.

## 1. LangGraph / LangChain 1.x

Base class `AgentMiddleware` (LC`middleware/types.py:387`), passed as `create_agent(middleware=[...])`.

| Need | Hook | Facts |
|---|---|---|
| (a) tool call before | `wrap_tool_call(self, request: ToolCallRequest, handler) -> ToolMessage \| Command` (types.py:682), `awrap_tool_call` (:764) | Block: return without calling `handler`. Replace: `request.override(tool_call=...)`. Hold: call `interrupt()` inside. Also sees calls to unregistered tools (TN:1065). |
| (b) tool result | same hook, after `handler` returns | Result may be `ToolMessage`, `Command` or a list; label all three. |
| (c) model call | `wrap_model_call(self, request: ModelRequest, handler)` (:511), `before_model` (:463), `after_model` (:487), async twins | `wrap_model_call` can short-circuit or edit messages and tools. |
| run edges | `before_agent` (:439), `after_agent` (:658) | Once per invocation. |

- `ToolCallRequest` (TN:147) has `tool_call`, `tool`, `state`, `runtime`. `ToolRuntime` (TN:1735) adds `context, config, store, tool_call_id, execution_info, server_info`; `server_info.user` is only set on LangGraph Server (LG`runtime.py:61`).
- Without `create_agent`: `ToolNode(tools, *, handle_tool_errors, messages_key, wrap_tool_call=, awrap_tool_call=)` (TN:785). A single wrapper, so we must compose.
- **Order:** first middleware is outermost (LC`factory.py:724-770`; [docs](https://docs.langchain.com/oss/python/langchain/middleware/custom)). An inner middleware can change arguments after an outer one approved them. Checks on final arguments belong innermost (last); result labelling belongs there too, though outer middleware can then rewrite the result.
- **Implement sync and async.** A middleware with only one raises `NotImplementedError` on the other path (types.py:762, 831). Bare `ToolNode` instead falls back to running the sync wrapper on the async path (TN:1264-1275).
- **Exceptions:** the tool does not run if our hook raises before `handler`. The default `handle_tool_errors` re-raises everything but `ToolInvocationError` (TN:405), which ends the run. With `True`, it becomes an error `ToolMessage`. Return a denial message; do not raise.
- **Provider-side tools:** provider-side tools given as dicts are never put in `ToolNode` (factory.py, "Setup tools", ~1150). They run at the model provider, so only `wrap_model_call` can remove them beforehand.
- **Existing overlap:** `HumanInTheLoopMiddleware` (batched, or `per_call` inside `wrap_tool_call`) and beta `AutoModeMiddleware` (`middleware/auto_mode.py`), an LLM classifier which blocks risky calls, but only for tools explicitly listed. Neither provides provenance, delegation or signed approvals.

**(d) State, checkpoint, store.** No middleware hook. Wrap the object:
- `BaseCheckpointSaver.put / put_writes / get_tuple / list` and async twins (`checkpoint/base/__init__.py:207, 309, 332, 270, 285`). `EncryptedSerializer` (`serde/encrypted.py`) offers encryption at rest.
- `BaseStore.batch / abatch` (`store/base/__init__.py:733, 745`) are the abstract primitives; writes are `PutOp` (:431). The best single choke point for memory provenance.
- `JsonPlusSerializer` is permissive by default; set `LANGGRAPH_STRICT_MSGPACK=true` (`serde/jsonplus.py:112-138`). Treat checkpoints as an attack surface.
- Default `durability="async"`: state is saved while the next step runs (LG`pregel/main.py:2855`). An external effect can precede its checkpoint. Use `"sync"` for guarded runs, plus our own intent log written before execution.

**(e) Subgraphs, handoffs, `Send`.** No dedicated hook. `Send`/`Command` are return values from nodes and tools (LG`types.py:811, 906`). A handoff made by a tool returning `Command` is visible in `wrap_tool_call`; `Send`/`Command` from ordinary nodes is not. Subgraphs do not inherit the parent agent's middleware `[inferred]`: middleware is compiled into each `create_agent` graph. Guard each one.

**(f) Interrupt, resume, cancel.**
- `interrupt(value, *, response_schema=None)` (LG`types.py:976`), resumed with `Command(resume=...)`. Needs a checkpointer. The node re-executes from its start ([docs](https://docs.langchain.com/oss/python/langgraph/interrupts)), and resume values are matched by order in the task. Nothing in the resume value identifies the approver.
- **Policy is re-run on resume.** The HITL docstring warns that if its `when` predicate then returns `False`, "the reviewer's answer is skipped and the tool runs, even if they rejected it" (LC`human_in_the_loop.py:378-382`). We need to persist the decision, not recompute it.
- **Parallel calls.** In `create_agent` each call is its own `Send` task (factory.py:2106-2137). An interrupt is not a failure (LG`pregel/_runner.py:631`), so siblings run and commit while one waits. In a custom graph, one `ToolNode` handles every call with `asyncio.gather` (TN:901): on resume the whole node, including completed siblings, runs again `[inferred]`.
- Cancel: `RunControl.request_drain(reason)` (LG`runtime.py:79-96`), passed as `control=`, is cooperative and checked between steps (LG`pregel/_loop.py:720-730`), raising `GraphDrained`. It does not stop a tool already running.
- Lifecycle observers: `GraphCallbackHandler.on_interrupt / on_resume` (LG`callbacks.py:87`).

**Not interceptable:** network, file or subprocess calls written inside a node or tool; direct `model.invoke()` in a node; direct `tool.invoke()`; provider-side tools; tokens already streamed before `after_model` `[inferred]`; `graph.update_state()` by the host (wrap the saver to see it). LangChain callbacks default to `raise_error=False` (`langchain_core/callbacks/base.py:508`): use them as observers, not gates.

**MCP in LangChain 1.7:** `langchain.mcp.MCPAdapter` (on FastMCP) puts tool annotations and `_meta` under `metadata["mcp"]["tool"]` and turns elicitation into `interrupt()` (`langchain/mcp/tools.py:240`, `adapter.py:127`).

## 2. Google ADK 2.x

**Plugins** (`BasePlugin`, ADK`plugins/base_plugin.py:40`) are global. Register through `App(plugins=[...])`; the `Runner(plugins=)` argument is deprecated (ADK`runners.py:392-400`). All are async, keyword-only:
`on_user_message_callback` (113), `before_run_callback` (135), `on_event_callback` (154), `after_run_callback` (173), `before_agent_callback` (197), `after_agent_callback` (216), `before_model_callback` (232), `after_model_callback` (252), `on_model_error_callback` (271), `before_tool_callback(tool, tool_args, tool_context)` (305), `after_tool_callback(..., result)` (329), `on_tool_error_callback` (356), `on_agent_error_callback` (391), `on_run_error_callback` (411).

- **Semantics** (ADK`plugins/plugin_manager.py:290-349`): registration order; first non-`None` return stops later plugins *and* agent callbacks. A plugin exception becomes `RuntimeError` and ends the run (fail closed). The two `on_*_error` notifications for agent and run swallow exceptions.
- **Tool pipeline** (ADK`flows/llm_flows/tools/_caller.py:482-665`): plugin before → agent before → confirmation gate → tool → plugin after → agent after. `tool_args` is one mutable dict, so **a later plugin or agent callback can change arguments after our check**. Register first so nobody can skip us, and re-verify the argument digest inside a wrapped `BaseTool.run_async` (ADK`tools/base_tool.py:168`).
- **After-tool:** a non-`None` value from us skips other after-callbacks; `None` lets an agent callback replace the result. `before_model_callback` is the last look before the model.
- **Tool confirmation:** `FunctionTool(require_confirmation=bool|callable)`, `McpToolset(require_confirmation=)`, or `tool_context.request_confirmation(hint=, payload=)` (ADK`agents/context.py:704`). A plugin can hold a call by requesting confirmation, returning a dict and setting `actions.skip_summarization=True`. On resume ADK checks that the tool, name and arguments match history (`flows/llm_flows/tools/_confirmation.py`, Checks 1-3). `ToolConfirmation` has only `hint, confirmed, payload` (ADK`tools/tool_confirmation.py`): **no approver identity, expiry or signature**. `payload` can carry our signed approval.
- **State:** `State.__setitem__` changes the live value immediately as well as the delta (ADK`sessions/state.py:131`). `on_event_callback` can edit an event before `append_event` (`runners.py:1582-1632`), but same-turn readers may already have seen the value. For durable control wrap `BaseSessionService.append_event` (:165), `BaseMemoryService.add_session_to_memory / add_events_to_memory / add_memory / search_memory`, and `BaseArtifactService.save_artifact / load_artifact`.
- **Sub-agents:** `transfer_to_agent` is a tool, so tool hooks see it. `AgentTool` starts a nested `Runner` with a fresh in-memory session and copied state; plugins propagate only while `include_plugins=True`, the default (ADK`tools/agent_tool.py`). ADK now discourages direct `AgentTool` use in favour of `mode='single_turn'` sub-agents.
- **Workflow 2.x:** `Workflow, Node, FunctionNode, JoinNode, Edge, RetryConfig` (ADK`workflow/__init__.py`). Tool nodes run *plugin* tool hooks but not agent callbacks (`workflow/_tool_node.py:234-315`). `FunctionNode` runs arbitrary Python with no tool hook.
- **Parallel calls** run as tasks; if one raises, siblings are cancelled, but completed effects stand (`_batch_executor.py:253-335`). Deny by returning a dict, not by raising.
- **Cancel:** `run_async(abort_signal=asyncio.Event)` (`runners.py:1162`), cooperative at flow boundaries; `is_aborted` is readable on the context.
- **`RemoteA2aAgent`** (ADK`a2a/agent/_remote_a2a_agent.py:768`): `a2a_client_factory=`, `a2a_request_meta_provider=`, `config=A2aRemoteAgentConfig(request_interceptors=[RequestInterceptor(before_request, after_request)], card_request_interceptors=...)`. `before_request` returning an `Event` aborts. **It fetches cards without passing a signature verifier** (:1113-1128); to verify, resolve the card ourselves and pass an `AgentCard`.
- **ADK as A2A server:** `A2aAgentExecutorConfig(execute_interceptors=[ExecuteInterceptor(before_agent, after_event, after_agent)])` (ADK`a2a/executor/config.py`). Request metadata arrives in `RunConfig.custom_metadata["a2a_metadata"]` (`converters/request_converter.py:117-140`). From peer event actions, only `escalate` and `skip_summarization` are honoured (`to_adk_event.py:325`).

**Not interceptable:** code inside a tool, `FunctionNode` or custom agent; code executors (`_code_execution.py:304, 437` call `execute_code` without tool callbacks; wrap `BaseCodeExecutor`); `ManagedAgent` server-side tools; Gemini built-in tools; an `AgentTool(include_plugins=False)`.

## 3. A2A

**Versions:** released spec is 1.0 (tags v1.0.0, v1.0.1 of 28 May 2026). `v1.1.0-rc` is tagged (commit dated 29 Oct 2026). a2a-sdk 1.4.1 speaks 1.0 and has a 0.3 compatibility layer. Sources: [spec at v1.0.1](https://github.com/a2aproject/A2A/blob/v1.0.1/docs/specification.md), [main](https://github.com/a2aproject/A2A/blob/main/docs/specification.md), [extensions](https://github.com/a2aproject/A2A/blob/main/docs/topics/extensions.md).

- **AgentCard:** name, description, supported_interfaces, provider, version, documentation_url, capabilities{streaming, push_notifications, extensions, extended_agent_card}, security_schemes, security_requirements, default_input/output_modes, skills, signatures, icon_url.
- **Extensions:** `AgentExtension{uri, description, required, params}`. Client activates with the `A2A-Extensions` header (comma-separated URIs); the server SHOULD echo activated ones. Data goes in `metadata`, keyed by URI; `Message` and `Artifact` also have an `extensions` list. Extensions may not add core fields or enum values, so no new task state: annotate an existing one. Breaking change = new URI, no silent fallback.
- **SDK default is weak:** `DefaultRequestHandlerV2(validate_required_extensions=False)` (A2A`server/request_handlers/default_request_handler_v2.py:144`). `required: true` is not enforced unless switched on. I found no code in `server/routes` that echoes the activated-extension header; we must add it.
- **Where metadata exists:** `SendMessageRequest, CancelTaskRequest, Message, Part, Artifact, Task`, both update events. **Not** on `GetTaskRequest, ListTasksRequest, SubscribeToTaskRequest`, nor on `TaskStatus` itself. Use service-parameter headers there.
- **Card signing** (spec 8.4): detached JWS over RFC 8785 JSON. SDK: `create_agent_card_signer`, `create_signature_verifier(key_provider, algorithms)` (A2A`utils/signing.py`), and `signature_verifier=` on the card resolver and client factory. Verification is only SHOULD, and one valid signature is enough. The key provider must pin trust: `jku` is chosen by the card author. Signatures cover cards only, not messages, tasks or artifacts.
- **Task states:** SUBMITTED, WORKING, COMPLETED, FAILED, CANCELED, REJECTED, INPUT_REQUIRED, AUTH_REQUIRED.
- **AUTH_REQUIRED** may chain across agents. New section 7.6.4 (main and v1.1.0-rc, absent from 1.0.x) says A2A "does not define the scope, representation, validity, or revocation semantics" of the authorization, and that these must come from the implementation, issuer "or an A2A extension". **This is the explicit opening for our profile.**
- **Cancel:** success "is not guaranteed" (3.1.5). No cascade to downstream tasks is defined.
- **Origin/trust:** no trust, sensitivity or provenance field in 1.0. `role` is only user/agent. 1.1-rc adds `Artifact.role` (client or agent), `Task.generation`, a `timeline` and `if_generation_match`; useful for ordering and races, not trust.
- **Delegation/revocation:** none in core.
- **Closest existing work:** experimental [CRATB-Auth](https://github.com/a2aproject/experimental-ext-cratb-auth) (draft v0.1; SD-JWT + OID4VP, key-bound, task-bound, multi-hop tunnelled identity challenges; Python SDK) and [OID4VP In-Task Authorization](https://github.com/a2aproject/experimental-ext-oid4vp-auth). Also AP2, Secure Passport and Traceability on the [list](https://github.com/a2aproject/A2A/blob/main/docs/topics/extensions-list.md). Reuse or compose; do not claim identity proof as new.

**SDK hooks:** client `ClientCallInterceptor.before/after` (A2A`client/interceptors.py`); headers via `ClientCallContext.service_parameters` and `with_a2a_extensions` (`client/service_parameters.py:49`). New plugin system (`plugins/base.py`): `ClientPlugin`, `ServerPlugin`, `ExecutionPlugin`, `TaskObserverPlugin`, `PushPlugin`. `before_*` reject by raising; **`after_*` and `on_*` exceptions are swallowed**, so response checks need `wrap_client_call` / `wrap_server_call`. Server: `RequestHandler.on_message_send, on_cancel_task...`; `AgentExecutor.execute/cancel(context, event_queue)`; `ServerCallContext{state, user, tenant, requested_extensions}`, whose docstring warns that a client-sent tenant is unauthenticated.

## 4. MCP

Current revision **2026-07-28** ([changelog](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2026-07-28/changelog.mdx)). Major break:
- **Stateless:** no initialize handshake, no session ID. Every request carries version and client capabilities in `_meta`. Taint or authority cannot be tied to an MCP session; it must travel per request.
- **Server-initiated requests are gone.** A server returns `InputRequiredResult` (`resultType: "input_required"`, `inputRequests`, `requestState`) and the client retries the same call with `inputResponses`. Servers MUST treat `requestState` as attacker-controlled. The SDK seals it with AES-GCM, TTL and principal binding (MCP`server/request_state.py`), a good pattern to copy.
- **Tasks** moved to extension `io.modelcontextprotocol/tasks` (`tasks/get`, `tasks/update`, `tasks/cancel`). No implementation found in the 2.4.1 wheel; only the bundled skills extension and apps.
- Roots, sampling, logging and dynamic client registration deprecated.

`_meta`: third parties use a reverse-DNS prefix; any prefix whose second label is `mcp` or `modelcontextprotocol` is reserved. `extensions` is negotiated in client and server capabilities.
Annotations: `ToolAnnotations{title, read_only_hint, destructive_hint, idempotent_hint, open_world_hint}`, untrusted unless the server is trusted. Content `Annotations{audience, priority, last_modified}`. **No trust or sensitivity label:** SEP-1913 was Draft in [March 2026](https://blog.modelcontextprotocol.io/posts/2026-03-16-tool-annotations/) and is not in the merged `seps/` folder; the interceptor proposal SEP-1763 is reported as [Draft](https://workos.com/blog/mcp-interceptors) (secondary source). Expect convergence risk.
Authorization: OAuth with audience-bound tokens (RFC 8707); servers MUST NOT accept or pass on other tokens; step-up scopes ([spec](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2026-07-28/basic/authorization/index.mdx)). So a delegation token must be separate from the access token. Form elicitation MUST NOT collect secrets; use URL mode.
Cancellation: closing the HTTP response stream, or `notifications/cancelled` on stdio; best effort. Task cancel is cooperative.

**SDK hooks (all "provisional: may change in 2.x")**: `Client(middleware=[async (message, call_next)])` with `message.with_meta({...})` (MCP`client/_middleware.py`, `shared/_middleware.py`); `MCPServer(middleware=[...])`, or a typed middleware class with `on_call_tool, on_list_tools, on_read_resource...` (`server/_method_middleware.py`); server `Extension.intercept_tool_call(params, ctx, call_next)`, which can block but **not rewrite arguments** (`server/extension.py`); `ClientExtension`. Pin the version.

Compatibility: ADK allows `mcp>=1.24,<3` and `a2a-sdk>=0.3.4,<2`, so adapters may meet either generation.

## 5. Later adapters

| Host | Hooks | Docs |
|---|---|---|
| OpenAI Agents SDK | `@tool_input_guardrail`, `@tool_output_guardrail` (allow / reject_content / raise), `needs_approval`, `RunConfig.call_model_input_filter`, `RunHooks` (observer) | names read in wheel; docs site not checked |
| Claude Agent SDK | `PreToolUse` (`permissionDecision`, `updatedInput`), `PostToolUse` (`updatedToolOutput`), `PermissionRequest`, `can_use_tool` | [hooks](https://code.claude.com/docs/en/agent-sdk/hooks) |
| Microsoft Agent Framework | `AgentMiddleware`, `FunctionMiddleware`, `ChatMiddleware`, `MiddlewareTermination`, `approval_mode` | [middleware](https://learn.microsoft.com/en-us/agent-framework/concepts/agents/middleware/) |
| CrewAI | `@on(InterceptionPoint.PRE_TOOL_CALL / POST_TOOL_CALL)`, `HookAborted`. **Other hook exceptions are swallowed: fail-open** | [tool hooks](https://docs.crewai.com/en/learn/tool-hooks) |

## 6. Libraries (PyPI JSON; date of latest release)

| Need | Candidates | Note |
|---|---|---|
| JOSE/JWT | **joserfc 1.8.0** (2026-11-03, BSD); pyjwt 2.15.1 (2026-09-28); jwcrypto 1.6.4 (2026-12-15, LGPL) | PyJWT is already used by a2a signing and mcp |
| Offline attenuation | **biscuit-python 0.5.0** (2026-12-22) | Pre-1.0. pymacaroons 0.13.0 dates from **2018**; macaroonbakery from 2023 |
| SD-JWT | sd-jwt 0.10.4 (**2024-02-16**) | Stale; interop risk |
| COSE/CWT | **cwt 4.0.0** (2026-11-09, MIT), cbor2 6.3.0 (2026-11-13) | pycose last released 2023-12 |
| Ed25519 | **cryptography 51.0.1** (2026-12-04); pynacl 1.6.2 (2026-01-01) | |
| RFC 8785 | jcs 0.3.0 (2026-11-06); rfc8785 0.1.4 (2024-09-27, Trail of Bits, beta) | Do not import a2a's private `_jcs.py`. Ship test vectors |
| RFC 9421 | http-message-signatures 3.1.0 (2026-12-03); http-sf 1.5.0 | Metadata still calls it a draft implementation |
| Cedar | **cedarpy 4.12.3** (2026-12-21); cedar-python 0.1.4 (2026-01-20) | Both third-party bindings, not verified as official |
| Rego | regopy 1.5.2 (2026-07-06, Microsoft rego-cpp); opa-python-client 3.0.1 (2026-12-25, needs an OPA server) | `regorus` is not on PyPI |
| Merkle / receipts | pymerkle 7.0.0 (2026-10-18, **GPLv3+**); pyscitt 0.17.0 (2026-11-26, client for Microsoft's CCF ledger) | No general SCITT library found. A hash chain plus RFC 6962 tree is small enough to own |
| Identity | spiffe 0.4.2 (2026-12-16); openfga-sdk 0.11.0 (2026-12-02) | optional |

## Consequences for the design

1. **In-process means advisory against hostile code.** Anything in the same interpreter can bypass hooks, patch them or read keys. Claim protection against a misled *model*, not malicious tools or dependencies. Strong guarantees need credentials held outside the agent process: a tool gateway or sidecar that only acts on a valid grant.
2. **Check twice.** Hook ordering permits argument changes after approval in both frameworks. Issue a grant over the canonical digest of (tool, arguments, principal, task, expiry, nonce) and verify it in a wrapped tool or gateway at execution.
3. **Resume is a replay.** Persist decisions; use single-use grants and idempotency keys; write intent before effect. Never recompute policy to interpret an earlier human answer.
4. **Neither host authenticates the approver.** A signed approval object, bound to the digest, must be ours.
5. **Stop is cooperative at every layer.** We can block the *next* guarded action quickly. We cannot halt an in-flight call or undo effects. Promise "no new guarded action after revocation is seen", with a stated propagation bound.
6. **Holding one call does not hold its siblings.** If a batch has linked risk, evaluate it in `after_model` (LangChain) or `after_model_callback` (ADK), before tools start.
7. **Coverage must be measured.** At start-up list tools, nodes, subgraphs, code executors, provider-side tools and `include_plugins=False`, and report or refuse what is unguarded.
8. **Labels survive only where we carry them.** The model mixes sources, so output labels must be conservative (join of everything in context). Store, checkpoint, session, memory and artifact services all need wrappers.
9. **Wire profile:** A2A extension URI, `required: true`, metadata keyed by URI, headers for calls lacking metadata; MCP reverse-DNS `_meta` plus capability `extensions`. Turn on SDK enforcement. Unaware peers drop the data, so missing metadata means *untrusted*, never *allowed*. Sign message-level data ourselves.
10. **Fail behaviour differs.** ADK plugins and LangChain wrappers fail closed; A2A `after_*`, LangChain callbacks and CrewAI hooks fail open. Conformance tests per adapter must include "the guard crashes".
11. **Novelty is narrower than it looks.** HITL, LLM risk gating, card signing and in-task identity proof already exist. The open space is the combination: provenance labels + attenuated, revocable delegation + digest-bound approval + cascading stop, across hosts and hops.

## Gaps
Nothing was executed; `[inferred]` items need a small test first. a2a-protocol.org and modelcontextprotocol.io could not be fetched directly, so spec text was read from the official GitHub repositories. Current status of SEP-1913 and SEP-1763 was not confirmed in their issue threads.
