# 7. The protocol: a profile on MCP and A2A

## 7.1 Why a profile and not a new protocol

A2A already lets agents find each other and run tasks. MCP already connects agents to tools. A third protocol would have to win both audiences first. Both have an official way to add what is missing:

- **A2A** has extensions: a URI on the agent card, a header to switch it on, and data in `metadata`. The unreleased 1.1 text (section 7.6.4) says A2A "does not define the scope, representation, validity, or revocation semantics" of authorization, and that these come from the implementation, the issuer or an extension. That is the gap this profile fits.
- **MCP** (2026-07-28) has `_meta` on every request and negotiated `extensions`. It has no sessions any more, so authority has to travel with each request anyway.

**MCP comes first.** In MCP the caller sees the tool's name and arguments, so a permit has a clear meaning. A2A agents are opaque: your permit says `bank.pay`, their real call is `gds.issue_ticket`. If the receiver decides how to translate, the receiver decides what you agreed to. So over A2A the profile carries only things both sides understand (7.5).

> The names below use `handfast.example` as a placeholder. Extension URIs and MCP prefixes must use a domain you own. Choose it before anything is published.

## 7.2 The envelope

One signed object, sent with each request. It travels as a JWS: a protected header with the algorithm and the key ID (`{"alg": "Ed25519", "kid": "...", "typ": "handfast+jws"}`), the body below, and the signature of the key that holds the last grant.

```json
{
  "v": "0.3",
  "task": "t_7Qm2...",
  "aud": "https://pay.example/mcp",
  "action": {
    "id": "a_01J...", "step": "s_4", "tool": "bank.pay",
    "digest": "sha256:9c1f...", "class": "R3",
    "pins": {"invoice": "sha256:77ab..."},
    "filled": ["currency"]
  },
  "grants": ["<root grant, JWS>", "<child grant, JWS>"],
  "approval": "<JWS or absent>",
  "labels": {
    "/amount": {"i": "untrusted", "r": ["acme", "acct-team"], "src": "mail"},
    "/payee":  {"i": "principal", "r": "public"}
  },
  "duties": [{"check": "vendor_verified", "kind": "code"}],
  "status": "<short signed stop status, JWS>",
  "iat": 1798329600, "exp": 1798329660, "nonce": "b64..."
}
```

| Field | Rule for the receiver |
|---|---|
| `kid`, signature | The key must be the holder named in the last grant. Otherwise refuse |
| `v` | Unknown major version: refuse. The URI carries the major version and the signed body the full one. If they disagree, refuse |
| `task` | A different ID for each audience, so partners cannot link their work to each other |
| `aud`, `exp`, `nonce` | Must match, be current, and be new in a durable store shared by all copies of the receiver. The nonce is a number used once |
| `action.digest` | Recomputed from the call as received |
| `grants` | Checked from root to leaf. Each may only narrow. Depth limit 8, checked before any signature |
| `labels` | May lower trust, never raise it. The receiver sets its own ceiling per partner |
| `duties` | The receiver runs them, or answers `unobserved`. Never silently dropped |
| `status` | Not older than the class allows. For R3 the receiver asks online |

**Signing.** Ed25519 signatures as JWS over canonical JSON (RFC 8785). Identifiers and money are strings, because the canonical form turns large numbers into inexact ones. Duplicate keys are refused. Small values that must not be guessed, such as an amount or diagnosis code, are sent as salted commitments. The goal text is never sent.

**Token format.** The grant sits behind an interface. The first build compares Tenuo warrants, Biscuit and a plain JWS chain, and picks one. A new token format is not a goal.

## 7.3 Where it goes

| | MCP | A2A |
|---|---|---|
| Announce | capability `extensions["example.handfast/guard"]` | `AgentExtension{uri, required: true}` on the card |
| Switch on | negotiated per request | `A2A-Extensions` header |
| Request | `_meta["example.handfast/envelope"]` | `metadata[URI]` on the request and message |
| Labels on content | `_meta` on the result, by JSON pointer | `metadata[URI]` on each Part and Artifact |
| Calls without metadata | none | `GetTask`, `ListTasks`, `SubscribeToTask`: signed HTTP headers (RFC 9421) |
| Hold or ask | `InputRequiredResult`; the client retries the same call | `INPUT_REQUIRED` or `AUTH_REQUIRED`, with a reason code in metadata. Extensions may not add states |
| Stop | grant revocation plus cancellation | `CancelTask` with a signed Stop in metadata |
| Enforce in code | server middleware `on_call_tool` | `wrap_server_call`; turn on `validate_required_extensions` |

The A2A Python SDK swallows errors raised in `after_*` hooks, so every check lives in the `wrap_*` hooks.

## 7.4 The conversation

**1. Meet.** The client fetches the card and verifies its signature with a key it already trusts. It never follows a key address given only by the card. The organisation's backing statement is checked against the receiver's own list of issuers. No match: `unbacked`, public data only.

**2. Ask.** The client sends the request with the envelope.

**3. Check.** The receiver runs the same gate with its own rules added. The stricter side wins.

```
 Buyer's gateway                               Seller's verifier
   | call + envelope(grants, labels, duties) ---> |  G0..G9
   | <--- INPUT_REQUIRED: reason G8, card data    |  R3 needs a yes
   |  person approves on their own device         |
   | same action id, + approval, new nonce -----> |  checks again at the sink
   | <--- result + labels + receipt               |  effect done once
   | countersigned receipt ---------------------> |  both keep the bundle
```

**4. Result.** Content comes back with labels, a receipt, and a result for each duty: proven, failed, unobserved. The buyer writes these down as the seller's claim, unless it had accepted that check's key beforehand.

**5. Stop.** See 7.6.

## 7.5 What a permit may say to an agent we cannot see inside

| Commitment | Fields | Meaning |
|---|---|---|
| `pay` | payee, amount, currency, reference | Money leaves up to this amount |
| `disclose` | data class, recipient, purpose, until | This data may go to this party |
| `book` | item, provider, price ceiling, cancel-until | A booking on these terms |
| `ceiling` | amount, currency, count | Upper limit for the whole job |

Anything else the other agent does is reported as `scope: unobserved`. It is not counted as covered.

## 7.6 Stop and closure

```
stop(task)  -> new epoch, signed
  1 refuse new actions here
  2 tell every partner that holds a grant
  3 fence our sinks, wait for running calls
  4 collect answers until the deadline
  5 CLOSED | OPEN [list] | ATTESTED BY seller.example
```

A partner's "stopped" is a signed claim. It proves who said it. It does not prove that it is true.

## 7.7 Partners who do not speak the profile

| Situation | Result |
|---|---|
| Unknown agent, no profile | Its content is untrusted. It may see public data only |
| Known partner that normally speaks it, but the data is missing | Refuse. The expected version is stored on our side, so stripping it does not help |
| Tool server without the profile | Our gateway enforces the limits before the call and reports the width gap |
| Partner drops our labels when passing work on | Not detectable. Covered only by contract |

## 7.8 Attacks on the profile

| Attack | Defence | What is left |
|---|---|---|
| Replay | nonce, audience, expiry, durable store | none inside the store's lifetime |
| Copying a grant | the holder signs every request | theft of the key itself |
| Removing the extension | peer pin, signed version | first contact |
| Raising trust in a label | receiver's ceiling | a partner that lies within its ceiling |
| Hiding bad news by sending old status | maximum age, online check for R3 | the published time bound |
| Long chains, huge batches | limits before cryptography | normal traffic floods |
| Clock differences | 60 s allowance, included in the bound | wrong clocks beyond it |
| Taking the status service down | R2 and R3 wait | the attacker can delay work. This is a deliberate choice |
| One "once" used at two shops offline | name one audience, or split the budget first | cannot be solved offline for an open list of shops |

## 7.9 Which problem each part serves

| Part | Problems |
|---|---|
| Labels | 1.1, 1.2, 1.3, 1.5 |
| Duties and check results | 2.3, 2.4 |
| Approval bound to action ID | 2.2, 3.5 |
| Class, step key, hold | 2.5 |
| Backing statement, holder signature | 3.1 |
| Permit and commitments | 2.1, 3.2 |
| Grant chain, budgets | 3.3 |
| Status, stop, closure | 3.4 |
| Receipts, countersignature | 3.5 |

Tool pins (1.4) work on each side separately and need no message.

## 7.10 Before publishing it

Open A2A proposals already overlap: #2041 (taint labels), #2585 (evidence of delegated authority), #2250 (reversibility classes), #1324 (undo). The better first step is to bring working test cases to those discussions. A separate extension makes sense once a second organisation wants to test against it.
