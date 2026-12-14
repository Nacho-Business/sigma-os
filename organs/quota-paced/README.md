# quota-paced

**Invariant:** quota windows (5-hour, weekly, monthly, or daily spend) emit deduplicated tripwire alarms (`50%`, `80%`, `95%`), hard-stop only when `cap_enforce=True` (fail-open tripwire by default), and failing models are isolated in a TTL-bounded quarantine so a healthy free-first router routes around dead lanes without manual panic.

**Falsifier:** any path where crossing 80% twice emits duplicate alarms, `cap_enforce=False` blocks work, `cap_enforce=True` allows spend past 100%, or a quarantined model is selected before its TTL expires.

**Consumer:** multi-provider routers and background job governors.
**Verifier:** `test_quota_pacer.py` (`pytest`).
