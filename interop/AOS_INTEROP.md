# Running SIGMA-OS Under AOS / UCF

AOS and SIGMA-OS solved two halves of the same problem:

- **AOS / UCF strength:** human-in-the-loop tap-card `YES` authority, clear role boundaries, Small-Fix Fast Path (`<=3` files, `<=50` lines), Discovery-First onboarding, and 6-tier evidence labeling.
- **SIGMA-OS / MAG strength:** deterministic, code-enforced local checks so critical invariants never rely purely on prompt memory.

You do not have to throw away your Hub bot, your specialist lineup, or your `YES` approval gate to use SIGMA-OS. Drop **[babelfish.png](../babelfish.png)** straight into your Hub or `Roster Law` chat for instant optical onboarding (or run `python boot/mag_grow.py --probe --aos-profiles /path/to/bot_profiles --init-spec mag_spec.json` and `--dry-run` -> `--apply` -> `--doctor`), then wire the deterministic local checks below underneath your existing workflow.

---

## 1. Stop Pinned-Rule Drift Across Bot Profiles

Instead of maintaining identical pinned rules by hand across 14+ bot profile markdown files:

```bash
# Render canonical numbered rules block from one JSON source
python organs/aos-bridge/profile_drift_lint.py \
  --canonical interop/examples/aos_canonical_rules.json \
  --render-block

# Fail CI / pre-rollover whenever any profile drifts or drops a rule
python organs/aos-bridge/profile_drift_lint.py \
  --canonical interop/examples/aos_canonical_rules.json \
  --profiles-dir /path/to/bot_profiles
```

Seal the profile directory after every intentional edit so unexpected tampering or rollover errors trigger immediately:

```bash
python organs/config-sealed/config_seal.py --dir /path/to/bot_profiles --exts .md .json update --by owner --note "phase2 baseline"
python organs/config-sealed/config_seal.py --dir /path/to/bot_profiles --exts .md .json verify
```

---

## 2. Guard Merged Multi-Role Bots (`Globe`, `Site`, `Research`)

When collapsing specialists into domain hubs on one host:

- **Public/Private Cross-Contamination (`Globe` pattern):** Run one repo per session (clear chat before switching from public fork PRs to private catalog maintenance), and run the executable release gate before every `git push`:

```bash
python organs/aos-bridge/public_release_gate.py \
  --root /path/to/public-repo \
  --blocklist-file interop/examples/aos_private_blocklist.txt
```

This checks for live tokens/secrets, hardcoded user home paths, Tailscale CGNAT IPs, your custom private-lane terms, missing `llms.txt`, and `LICENSE` vs `README.md` contradictions, plus optional commit-bound `Review CLEAR` receipts (`--review-receipt`).

- **Role Bleed (`Research` pattern):** Prefix task handoffs with an explicit mode header (`WORK_MODE: SCOUT | ANALYST | TRACKER | LICENSE | TAX_AUDIT`) and write raw lookups to a separate file from claim scoring.

---

## 3. Harden Private Financial / Credential Isolation on a Shared Box

Sidebar separation prevents accidental *conversational* context mixing, which is valuable. However, on a shared Linux host without OS boundaries, any prompt-injected bot can read sibling directories on disk. Isolate private tax/financial folders at the OS layer (dedicated Linux user or `chmod 700` directory + container mount exclusion) in addition to profile rules.

---

## 4. Prevent Weekly Cap Lockouts & Duplicate Daemon Churn

- Use `organs/quota-paced/quota_pacer.py` to emit deduplicated `50% / 80% / 95%` window tripwires (`5h` and `weekly`) and route non-critical or high-volume checks onto free/local lanes before hitting Friday lockouts.
- Use `organs/duplicate-service-gate/duplicate_gate.py` on background routines so silent duplicate processes don't burn parallel quota unnoticed.
