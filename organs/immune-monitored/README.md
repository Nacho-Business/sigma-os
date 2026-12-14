# immune-monitored

**Invariant:** every organ reports real status (`healthy`, `paused`, `unhealthy`, or `degraded`) without silent `except: pass` masking. Intentionally parked organs with a pause marker file resolve cleanly to `paused` instead of triggering false-dead alarms, while I/O or probe errors emit explicit diagnostics.

**Falsifier:** any path where a paused organ reports `unhealthy`, a stale/corrupt heartbeat reports `healthy`, or an unreadable heartbeat silently passes with zero diagnostic detail.

**Consumer:** fleet monitors, cron health checks, and supervisor daemons.
**Verifier:** `test_immune_shell.py` (`pytest`).
