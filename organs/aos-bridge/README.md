# aos-bridge

**Invariant:** prose rules across multi-bot rosters never drift silently (empty directories, duplicate rules, and unexpected extra rules fail closed), and public releases run defense-in-depth checks for secrets, personal host paths, private-lane terms, missing `llms.txt`, and `LICENSE` vs `README.md` contradictions. Note: `public_release_gate.py` is a local defense-in-depth scanner, not a complete security boundary.

**Falsifier:** any path where an empty/wrong profiles directory, duplicate/unexpected rule, bare unqualified `release-gate: allow`, missing required blocklist, secret pattern, personal home path, private-lane term, missing `llms.txt`, or license mismatch passes.

**Consumer:** AOS-style multi-bot rosters (`Research`, `Site`, `Globe`, `Hub`) and UCF/open-source release bundles.
**Verifier:** `test_aos_bridge.py` (`pytest`).
