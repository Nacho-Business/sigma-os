# closed-harvest-loop

**Invariant:** harvested findings cannot die unread in an inbox folder. Every consumed item produces a verifiable `op="consume"` receipt, conservative self-grades (`self_grade <= outside_grade`) are never punished while inflation trips probation, novel findings enter a deduped queue, and parallel workers serialize appends under a lock so receipt hash chains never fork.

**Falsifier:** any path where the same item is consumed twice, an honest under-claim trips `non_inflation` probation, an already-implemented artifact re-enters the queue, or concurrent writes fork a hash-linked chain.

**Consumer:** harvest/digest workers, probation ratchets, compounding queues, and multi-worker device seats.
**Verifier:** `test_closed_harvest_loop.py` (`pytest`).
