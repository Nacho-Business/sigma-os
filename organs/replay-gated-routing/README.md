# replay-gated-routing

**Invariant:** no placement or routing heuristic enters production without beating the availability-only control on a chronologically held-out set of paired replays (all training transfers strictly precede `cutoff_ts` via `ts_end_utc`, failed attempted replays are never dropped before scoring, wire locality activates only above `--min-transfer-bytes`, and exit code `2` reports `INSUFFICIENT_DATA` without fabricating samples).

**Falsifier:** any path where a post-cutoff transfer leaks into link calibration, a faster-but-failing candidate passes despite lower `verified_ok_rate`, a `< min_transfer_bytes` handoff applies wire cost, or missing holdout/transfer data crashes instead of exiting `2`.

**Consumer:** mesh dispatchers evaluating new placement scorers (direct locality, compute-aware routing, or geometric proxies).
**Verifier:** `test_replay_gated_routing.py` (`pytest`).
