# violation-ratcheted

**Invariant:** legacy debt is frozen in a baseline register and only shrinks over time. Any *new* violation fails `check`; `baseline-update` requires explicit `--by` and `--note`; `prune` removes fixed scanner-domain findings while preserving external-namespace claims untouched.

**Falsifier:** any path where a newly introduced violation passes `check`, `baseline-update` mutates the baseline silently without explicit arguments, or `prune` deletes an external-namespace claim.

**Consumer:** CI checks and local pre-commit/gate loops over Python and Markdown trees.
**Verifier:** `test_violation_ratcheted.py` (`pytest`).
