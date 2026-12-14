# immune-monitored

**Invariant:** every organ reports real status (`healthy`, `paused`, `unhealthy`, or `degraded`) without silent `except: pass` masking. Intentionally parked organs with a pause marker file resolve cleanly to `paused`, probe errors emit explicit diagnostics, and HTTP probes enforce an explicit scheme (`http`/`https`) and host allowlist (`127.0.0.1`, `localhost`, `::1` by default) before making requests.

**Falsifier:** any path where a paused organ reports `unhealthy`, a stale/corrupt heartbeat reports `healthy`, or a `file://` / metadata IP / off-allowlist HTTP probe executes instead of rejecting cleanly.

**Consumer:** fleet monitors, cron health checks, and supervisor daemons.
**Verifier:** `test_immune_shell.py` (`pytest`).
