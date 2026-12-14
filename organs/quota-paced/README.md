# quota-paced

**Invariant:** quota windows (5-hour, weekly, monthly, or daily spend) emit deduplicated tripwire alarms (`50%`, `80%`, `95%`), persist deduplication across restarts via `AlarmLedger`, operate as an advisory tripwire unless `cap_enforce=True` (never misrepresent `cap_enforce=False` as a hard quota wall), and isolate failing models in a TTL-bounded quarantine.

**Falsifier:** any path where crossing 80% twice emits duplicate alarms (including across process restarts with `AlarmLedger`), `cap_enforce=False` silently claims hard enforcement, `cap_enforce=True` allows spend past 100%, or a quarantined model is selected before its TTL expires.

**Consumer:** multi-provider routers and background job governors.
**Verifier:** `test_quota_pacer.py` (`pytest`).
