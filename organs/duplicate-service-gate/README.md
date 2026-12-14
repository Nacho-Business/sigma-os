# duplicate-service-gate

**Invariant:** duplicate background daemons and window-stealing / overlapping scheduled tasks are detected and classified without executing termination directly. `decide_actions()` always returns an advisory classification plan (`executes_kill: false`), keeping `observe_only` separate from `recommended_terminations`, and scheduled jobs must be headless and single-instance (`IgnoreNew`). Any external process killer consuming this plan requires its own explicit authorization boundary.

**Falsifier:** any path where a duplicate daemon stack triggers an unrequested classification, `--kill-class` mixes `observe_only` into `recommended_terminations`, or a non-headless / parallel-instance scheduled task passes audit.

**Consumer:** cron/Task Scheduler watchdog beats and pre-deploy service checks.
**Verifier:** `test_duplicate_gate.py` (`pytest`).
