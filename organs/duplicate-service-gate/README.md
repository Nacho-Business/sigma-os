# duplicate-service-gate

**Invariant:** duplicate background daemons and window-stealing / overlapping scheduled tasks are caught before they pile up. Scoped `--kill-class` enforcement keeps report-only `would-kill` observations separate from active `kill` actions, and scheduled jobs must be headless and single-instance (`IgnoreNew`).

**Falsifier:** any path where a duplicate daemon stack below/at threshold triggers a false kill, a `--kill-class` filter kills an unselected class, or a non-headless / parallel-instance scheduled task passes audit.

**Consumer:** cron/Task Scheduler watchdog beats and pre-deploy service checks.
**Verifier:** `test_duplicate_gate.py` (`pytest`).
