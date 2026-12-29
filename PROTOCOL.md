# The Handfast protocol

**Draft 0.3.** This page describes what the code in this repository sends and checks today. The longer design, with parts
that are not built yet, is in [spec/07](spec/07-protocol-profile.md).

## What it is for

MCP says how an agent calls a tool. A2A says how agents pass work to each other. Neither says how the person's limits
travel with the request. The A2A specification leaves this open on purpose: it "does not define the scope, representation,
validity, or revocation semantics" of an authorization decision, and leaves them to the implementation, the credential
issuer or an extension
([section 7.6.4](https://github.com/a2aproject/A2A/blob/main/docs/specification.md#764-in-task-authorization-scope)).

Handfast is a proposal for that missing part. It adds one signed object, the **envelope**, to a request that already
exists. It needs no new transport and no new token format.

## Three problems, and the part of the message that addresses each

| Problem | In the envelope | What the receiver does |
|---|---|---|
| **Hijacking:** outside text steers the agent | `labels`: the origin of each argument | Refuses a value from a lower origin than the grant asks for, unless a person approved this exact action |
| **Oversight:** nobody really checked | `approval`, `action.digest`, `action.step` | Checks that the approval is for this digest, runs its own required checks, counts calls and sums, runs each step once, asks whether the task was stopped |
| **Authorization:** nobody can show who allowed it | `grants`, `aud`, the signature | Follows the chain from an issuer it accepts to the key that signed, and refuses a link that is wider than the one before |

## The objects

Every signed object is a compact JWS (RFC 7515) with Ed25519. The payload is canonical JSON (RFC 8785). The `typ`
header says what it is, so one kind cannot be passed off as another.

| Object | `typ` | Signed by | Says |
|---|---|---|---|
| **Grant** | `handfast-grant+jws` | the person or organisation, then each holder in turn | which tools, which values, how often, until when, for which key |
| **Approval** | `handfast-approval+jws` | a person's key | yes to one action digest, and to the card that was shown |
| **Envelope** | `handfast-envelope+jws` | the holder of the last grant | this action, now, for this receiver |

### Envelope

```json
{
  "v": "0.3",
  "task": "hosting-bills",
  "aud": "https://pay.example/mcp",
  "action": {
    "id": "act_...", "step": "s1", "tool": "bank_pay",
    "digest": "sha256:9c1f...", "class": "R3", "pins": {}, "filled": [],
    "server_key": "", "tool_pin": "sha256:77ab...", "destination": "acct:hosting"
  },
  "grants": ["<root grant>", "<narrower grant>"],
  "labels": {
    "/payee":  {"i": "principal", "r": "public", "src": "principal"},
    "/amount": {"i": "untrusted", "r": "public", "src": "tool:read_invoice"}
  },
  "approval": "<optional>",
  "duties": [],
  "iat": 1798329600, "exp": 1798329660, "nonce": "..."
}
```

The arguments are not in the envelope. The receiver takes them from the request and recomputes the digest, so a value
changed on the way no longer matches.

### Origins

`untrusted` < `vouched` < `operator` < `principal`

| Origin | Means |
|---|---|
| `principal` | the person the agent works for |
| `operator` | the team that runs the agent, or its code |
| `vouched` | an outside source that someone stands behind |
| `untrusted` | everything else: web pages, mail, files, unknown tools |

A label can only make the receiver stricter. A missing or unreadable label counts as `untrusted`. The receiver can set a
`ceiling`, the highest origin it will believe from this sender.

### Grant

```json
{
  "grant": "{\"id\":\"root\",\"task\":\"hosting-bills\",\"audience\":\"self\",\"permits\":[...],\"expires_at\":...}",
  "holder_key": {"kty": "OKP", "crv": "Ed25519", "x": "..."},
  "parent": null
}
```

`parent` is the hash of the token before it. A permit names a tool and a limit for each argument (`eq`, `in`, `max`,
`min`, `under`, `starts`, `any`, `open`), and can add `max_calls`, `sum_max`, `checks`, `fill` (the lowest origin accepted
for an argument) and `unattended`.

## Where it travels

| | MCP | A2A (experimental) |
|---|---|---|
| Announced as | not announced yet | an `AgentExtension` on the agent card |
| Carried in | `_meta["io.github.lokesmci/handfast-envelope"]` of `tools/call` | `metadata["https://github.com/lokesMCI/Handfast/ext/guard/v0"]` |
| Checked in | server middleware `on_call_tool` | `wrap_server_call` |
| What is bound | tool name and every argument | the whole request: text, files, links, data, task, reply address and metadata. For a cancel, the task ID |
| A refusal is | a tool result with `isError` | an `InvalidRequestError` |

These names are identifiers under the project's GitHub account. Nothing is fetched from them.

### Over A2A

Agents on A2A do not show each other their tools, so there are two actions with fixed names:

| Action | Arguments | Used for |
|---|---|---|
| `a2a.send_message` | `content`: the message hash | sending, with or without streaming |
| `a2a.cancel_task` | `id`: the task | cancelling |

The **message hash** is SHA-256 over `handfast/a2a-message/v1`, one zero byte, and the canonical JSON (RFC 8785) of the
`SendMessageRequest` in its Protobuf JSON form, with only the envelope taken out. Both sides compute it from the request they
hold. The step is the message ID, so the same message is accepted once.

Reading a task needs no envelope, so who may read stays with the server's own login. Every other method is refused,
including setting a push address for an existing task, because no grant can describe it yet.

## What the receiver does

If any step fails, the action does not run. The sender is told only "This action was not carried out." The reason stays
with the receiver.

1. Read the envelope. No envelope means a refusal, unless this server was set up to accept calls without one.
2. Check the type and the major version.
3. Check the grants from the first to the last: an accepted issuer, each signed by the holder before it, none wider, none
   expired, at most 8.
4. Check that the envelope is signed by the holder of the last grant.
5. Check the audience, the time (at most 300 seconds of life), the task and the tool.
6. Recompute the action digest from the request as it arrived.
7. Refuse a nonce or a step that was already used.
8. Check that every grant in the chain allows these values and has calls and amounts left.
9. Run the checks that the grant or the tool requires, on this side.
10. Judge the origins. If they are too low, or the action cannot be undone and is not marked `unattended`, look for an
    approval of this exact digest.
11. Ask whether the task was stopped. An action that cannot be undone needs this check to be available.
12. Record the nonce, the step, the calls and the sums in one place, testing the limits again as they are written.

The receiver uses its **own** description of its tools. A sender that calls a payment harmless does not make it so.

The code is [`verifier/__init__.py`](src/handfast/verifier/__init__.py), about 330 lines. The tests are in
[`tests/test_protocol.py`](tests/test_protocol.py).

## What it does not do yet

- **Origins are claims.** The sender signs them. A dishonest sender can lie up to the receiver's ceiling.
- **Readers (`r`) are carried but not judged by the receiver.** The rule about who may see the data runs on the agent's side.
- **Duties are carried and reported as `unobserved`.** They are not enforced. Use `checks` in the grant for that.
- **`status` is reserved.** The stop check is a function you give the verifier, not a message in the protocol.
- **Shared budgets** that span several tools cannot be checked by one receiver, so a grant that uses one is refused there.
- **MCP capability negotiation, receipts in replies and remote stop** are designed in [spec/07](spec/07-protocol-profile.md) and
  not built.
- **Over A2A, a link is covered but not the file behind it.** The HTTP headers and the partner's reply are not signed either.
  The reply is treated as outside text.
- There is one implementation, in Python. No one outside this project has reviewed it.

## Writing your own

You need Ed25519 JWS, RFC 8785 canonical JSON and SHA-256. The digest is SHA-256 over `handfast/action/v1`, one zero byte,
and the canonical JSON of the fields in [`core/canonical.py`](src/handfast/core/canonical.py). Money and identifiers are
strings, and floats are refused. Shared test vectors would be the most useful next contribution.
