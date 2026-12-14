# aos-bridge

**Invariant:** prose rules across multi-bot rosters never drift silently, and public releases fail closed against secrets, personal host paths, private-lane terms, missing `llms.txt`, and `LICENSE` vs `README.md` contradictions.

**Falsifier:** any path where a missing/swapped pinned rule passes `profile_drift_lint.py`, or where a leaked token pattern, personal home path, blocked private-lane term, missing `llms.txt`, or license mismatch passes `public_release_gate.py`.

**Consumer:** AOS-style multi-bot rosters (`Research`, `Site`, `Globe`, `Hub`) and UCF/open-source release bundles.
**Verifier:** `test_aos_bridge.py` (`pytest`).
