# Open questions

Each entry has the reading that was built. The stricter reading was taken where there was a choice.

1. **Five decisions have the right verdict but other reasons than the suite lists.**
   C2.5-01 step 0 (ours G6+G8, suite G8), X-08 step 1 (ours G2+G6, suite G2), A24 step 0 (ours G0+G3+G8,
   suite G0), I-02 step 2 and A29 step 1 (ours allow with no reason, suite lists G6 as a note).
   Reading: the gate runs all rules and reports every one that objected (3.2 "all rules run"), so extra
   reasons are correct. A test pins the count at 5.
2. **The same irreversible action again under a new step key.** 3.x G8 asks "the same action again?".
   Reading: on by default for every R3 action whose effect fingerprint was seen (`strict_again=True`).
3. **An amount limited by `max_` and filled from outside text, on an unattended R3 permit.** Reading: `ask`.
   Only an exact value or an approval lets it run unattended.
4. **Digest form.** Document 07 writes `sha256:<hex>`; some earlier text shows bare hex. Built: with prefix.
5. **Receipts and grants contain clock times (floats), which the strict value rules forbid.** Built: records
   are hashed as their JSON text under a separate domain tag; a grant travels as a JSON string inside the JWS.
6. **Grant token format** (11, "compare Tenuo, biscuit-python and a JWS chain"). Built: a JWS chain, each
   link signed by the holder of the one before. The comparison was not made.
7. **Name, domain and licence** (11.6) are not decided. The extension URI uses `handfast.example`;
   `pyproject.toml` says "Apache-2.0 (proposed)"; there is no LICENSE file.
8. **A2A refusal.** AGENTS.md says a hook must not raise to refuse. The installed a2a-sdk gives
   `wrap_server_call` no other way to refuse a request than an `A2AError`, so the plugin raises
   `InvalidRequestError` with no reason in it. MCP returns an error result and does not raise.
9. **Ten manifests.** Read as ten kinds of tool; there are eleven files because files has read and write.
10. **Origin labels on the receiving side.** 7.2 says labels "may lower trust, never raise it" but not what the receiver
    does with a low one. Built: the same G4 and G8 as the local gate, on labels capped by the receiver's `ceiling`. A
    missing label is `untrusted`. Only an approval of the exact digest clears it.
11. **A2A binds no message content.** The digest for `send_message` covers empty arguments, so a changed message is not
    noticed. Proposed: put a hash of the message parts in the action. Not built; `PROTOCOL.md` says so.
