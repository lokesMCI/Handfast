# Core design v1 (after the feature and failure-case agents)

Supersedes v0. Everything in v0 not changed here still stands. Finding numbers: C = feature agent, M = failure-case agent.

## Changes to the objects
- **Charter** gains: `approvers` (reason code or tool -> role or person), `stop_authority`, `budgets` (named, with unit, shared by several permits), `checks` attached to a tool (not only to a permit), `exclusive` (groups of actions content may not choose between), `prohibit` for tools and for resources, `signer_level` = `device | authenticated_session | operator`. Only the reviewed charter carries `principal`; raw chat text does not. Pasted parts are `untrusted` with private readers. (C6, C12, M-04, M-05, M-08)
- **Permit** vocabulary: `eq, in, max, min, under, open, any`. `under` replaces `prefix`: resolve, then compare whole path parts and exact host. `open` = "a value may be found on the way, always confirm it". Every value is typed (money needs a currency). Lists pass if each entry passes. `any` on a control arg of an R3 tool is refused at signing unless the operator overrides. Counts belong to the permit. (C11, M-03, M-24, M-27, M-29)
- **Manifest** gains `egress` (does the call send anything outside, even a search or a URL fetch), `data_scope`, `opaque` (shell, SQL, browser: arguments we cannot judge), `effect_when` (class depends on the target, e.g. workflow files, lock files, hooks, agent instruction files = R3), `undo_until`. Pinned tool text joins as `operator`. (C1, C4, M-13, M-17, M-19)
- **Label**: missing integrity = `untrusted`; missing readers = the parties of the channel it came from (for a store: its owner). The receiver sets a cap per backed issuer, at most `vouched`. A store has labels per item version; a version written by an unknown process is `untrusted`. (C8, M-06, M-15)
- **Action** = signed envelope `{action_id, step_key, digest, grant_id, audience, time, nonce}` signed by the holder key. Approval and single use bind action_id as well as digest. The same step key returns the first receipt; the same R3 digest with a new step key asks "again?". (C10, M-10)
- **Receipt** names its writer level: `in_process` (never called proof), `gateway`, `service`; outcome may be `unknown`. One hash chain per writer, merged by root. (C7, C19)
- **Stop** = root epoch plus a list of revoked grant ids; it freezes re-granting of the same tools under that parent until the person lifts it. Undo grants are minted before the original action, exact args, one use, valid after a stop. (C9, C16, M-09)
- **Check result**: proven / failed / unobserved, with runner key and kind (`code | model | human`). A model pass never satisfies a `code` or `human` check. If this root changed what the check measures (test files, checker settings), the result counts as unobserved. (C14, M-16)

## Verdict order: deny > hold > ask > allow
Holds resolve first, so nobody is asked before the checks report. A hold has an expiry; expiry = deny. (C17, M-11)
A refusal of something new in a tainted context is **parked**: denied now, no prompt, listed for a clean review in which the person can amend the charter. It is neither silent nor an interruption. (C5, open decision of the failure-case agent)

## Rules v1
| Rule | Check | If it fails |
|---|---|---|
| G0 form | strict types; every arg the permit limits is present (the manifest may fill a known default first); budgeted amounts are zero or more; canonical numbers | deny |
| G1 alive | root and every link not stopped, not expired; holder signature, audience, nonce; status fresh enough for the class | deny; status unreachable: R0/R1 run within the lease, R2/R3 hold |
| G2 tool | server key + name + text + schema + manifest equal the pin | deny, tool quarantined, difference shown to the operator |
| G3 scope | not prohibited; some permit covers tool and args in every link; `opaque` tools never run unattended while any prohibition exists | prohibited: deny. Outside, clean: ask (amend). Outside, tainted: deny + park |
| G4 origin | each control arg: a constant the charter lists for this same tool and arg, or a label that meets `fill`. Default `fill`: R0/R1 `untrusted`, R2/R3 `operator`. `open` always asks when the value is not listed. Tainted choice inside an `exclusive` group | ask, origin shown |
| G5 flow | for every call with egress or R2/R3: readers of all data that can be in the payload include the resolved destination (service + account + object) | clean, or destination is a charter constant: ask. Tainted and not a charter constant: deny + park |
| G6 budget | dry read of permit counts and named budgets; reserved only on final allow; settled on outcome; `unknown` keeps the reservation | clean: ask; tainted: deny + park; counter unreachable: R2/R3 hold |
| G7 checks | every check on tool, permit and ancestors | failed: deny; unobserved: R0/R1 allow and record, R2/R3 hold |
| G8 finality | R3 (or R2 whose undo is missing or expired) needs an approval, unless `unattended`. `unattended` holds only if clean, or if every control arg is `eq` (or picked by a coded selector) | ask |
| G9 attention | at most N asks per task, k per untrusted source | above N: hold (task paused, reported as unfinished); above k: park without asking |
Approval: right approver for each reason; clears only listed ask reasons; one action id; or a batch card listing up to 20 action ids with removable rows. Never clears deny or hold.
At the sink, immediately before the effect: G1, G2, digest, destination, single use again.

## The usefulness problem and its answer
One untrusted item taints a context for good. Four exits, in order of preference: (1) R0/R1 work continues freely; (2) the quarantined reader returns a typed value behind a handle, so the planner stays clean; (3) **clean fork**: planner starts a new context from charter plus handles; (4) park. Whether real agents finish real work this way is **unknown** and is the first thing the build must measure. Go/no-go gate in the plan.

## What stays unsolved on purpose
Lies in text to a person (1.1, 1.2); attacker picks among allowed values (1.2); permitted reader passes data on (1.3); honest text with a dishonest server (1.4); dishonest peer drops a label (1.5: falls back to untrusted only if the peer is not capped higher); limits nobody named (2.1); an informed wrong yes (2.2); silently weak work (2.3); effects by credentials outside the gateway are only detected (2.4); calls already sent (2.5, 3.4); a backed but dishonest firm (3.1); services that ignore the envelope (3.2); offline "once" at two places (3.3); who pays (3.5).
