![SIGMA-OS Hero Banner](sigma_banner.png)

# SIGMA-OS - Sovereign Infrastructure for Governed Mesh Agents

**Take your data home. See what you have before you set anything up.**

Your first quest is to bring one export home. Use the app's export option, or start with notes and files you already have. Put a copy in a folder you control and run this from a local SIGMA-OS checkout:

```bash
python organs/babelfish-protocol/local_inventory.py "my-exports"
```

You get a count, total size, and format breakdown. The inventory runs offline using file metadata. Keep the copy, then choose what you want to do with it.

SIGMA-OS is a local-first toolkit for adding approval checks, quota tracking, configuration seals, and verifiable receipts to an existing agent setup. It can sit under an AOS or UCF chat hub or help you build a fleet across your own devices and providers.

## Babelfish Protocol (Stick This Fish in Your Chatbot)

![SIGMA-OS Babelfish Protocol Card](babelfish.png)

Attach `babelfish.png` in a vision chat, or scan its QR code to read the same versioned load request. In chat, ask:

> *"Open a read-only SIGMA-OS onboarding preview."*

The card opens the [six-step onboarding path](START_HERE.md): load, verify, discover, plan, approve, and receipt. Its QR and `sigma_load_request_v1` PNG metadata carry a preview request. The original PNG also carries the repo correspondence metadata and embedded bootstrap for the established verification and extraction CLI:

```bash
python organs/babelfish-protocol/onboarding.py --image babelfish.png --repo .
python organs/babelfish-protocol/babelfish.py verify babelfish.png --repo .
python boot/mag_grow.py --init-spec mag_spec.json
python boot/mag_grow.py --spec mag_spec.json --home sigma-workspace --dry-run
```

Review the spec, planned actions, target path, and emitted `plan_id`. When you approve the plan, pass `--apply --approved-plan <plan_id>`. Then run `python boot/mag_grow.py --doctor --repo . --home sigma-workspace --json` to verify the configuration seal and emit the bound receipt.

## Start Here

- New to this repository? Read **[START_HERE.md](START_HERE.md)** for the offline first quest, chat-only preview, AOS/UCF, and local seed paths.
- Looking for contributor rules? Read **[CONTRIBUTING.md](CONTRIBUTING.md)** (UCF-aligned authority, 6-tier evidence labels, Small-Fix Fast Path).
- Running AdventureNLearn's AOS or UCF? Read **[interop/AOS_INTEROP.md](interop/AOS_INTEROP.md)**.
- Agent index: **[llms.txt](llms.txt)**.

## Verify Cold (Zero Keys, Zero Network)

```bash
git clone https://github.com/Nacho-Business/sigma-os.git && cd sigma-os
python -m pytest organs -q
python verify_seed.py
```

`verify_seed.py` verifies `SEED_MANIFEST.sha256`, runs `organs/aos-bridge/public_release_gate.py` against this repository, and runs the full `pytest organs -q` suite.

---

## Architecture: Self-Contained Organs

### Core Fleet & Substrate Organs (v2 Baseline)
| Organ | Invariant Enforced |
|---|---|
| `organs/consent-gated-join/` | Hardware joins only by explicit owner act + live proof of generation (`mag_introduce.py`, `fleet_enroll.py`). |
| `organs/cost-priced/` | Marginal watts cost accounting and enrollment ledger (`fleet_cost_ledger.py`). |
| `organs/dispatch-exactly-once/` | Exactly-once queued work dispatch without duplicate execution (`route1_dispatch.py`). |
| `organs/fleet-visible/` | Real-time node health dashboard (`fleet_heartbeat_collect.py`, `fleet_door.py`). |
| `organs/merkle-chained-memory/` | Tamper-evident hash-chained memory logs and notarized seals. |
| `organs/retention-bounded/` | Dry-run-first log compression/deletion sweeps (`log_smith.sh`, `scan_smith.sh`, `room_rotate.py`). |
| `organs/thermal-decay-guard/` | Thermal/battery decay backoff guard for edge hardware. |

### Operational & AOS/UCF Interop Organs (v2026.12 Unified MAG Seed)
| Organ | Invariant Enforced |
|---|---|
| `organs/config-sealed/` | CRLF/LF-normalized SHA-256 register over configs and bot profiles (`config_seal.py`). |
| `organs/violation-ratcheted/` | Baseline-frozen debt ratchet that fails on any new violation (`violation_ratchet.py`). |
| `organs/duplicate-service-gate/` | Scoped `--kill-class` duplicate daemon detection + headless `IgnoreNew` task audits (`duplicate_gate.py`). |
| `organs/quota-paced/` | Deduped `50/80/95%` window tripwires (`5h`/`weekly`/daily), fail-open cap switch, TTL failure quarantine (`quota_pacer.py`). |
| `organs/closed-harvest-loop/` | Idempotent `op="consume"` wave digests, non-inflation probation gate, novelty dedupe, thread-locked receipt chain. |
| `organs/immune-monitored/` | Tri-state organ monitor (`healthy`, `paused`, `unhealthy`, `degraded`) with clean pause-file support (`immune_shell.py`). |
| `organs/aos-bridge/` | Canonical profile drift linter (`profile_drift_lint.py`) + executable release safety gate (`public_release_gate.py`). |
| `organs/babelfish-protocol/` | Optical LLM card (`babelfish.png`) + embedded `sigma_babelfish_v1` PNG chunk, Merkle multiproof verifier (`babelfish.py`), offline inventory (`local_inventory.py`), and onboarding readback (`onboarding.py`). |
| `organs/replay-gated-routing/` | Chronological paired replay harness for routing placement changes (`standing_wave_replay.py`). |
| `organs/bounded-walk/` | Iterative `os.scandir` directory walker with symlink/reparse skipping and directory pruning (`bounded_walk.py`). |

### Substrate Directories
- `AGENTS.md` - repository laws for Codex CLI, Claude, OpenCode, and Gemini agents.
- `boot/` - Kintsugi machine-absorption ISO pipeline, `boot/mag_grow.py` (Hermes-style probe/dry-run/apply/doctor with bound plan/approval/receipt IDs), `boot/codex_auto_update.py` (worktree-isolated Codex branch + PR auto-updater), and zero-dependency `sigma_spore_capsule.py`.
- `fleet/` - Capability-routed provider matrix, node envelopes, and allowlists.
- `kernel/` - Native C99 organs (`bare_gguf_loader.c`, `bare_ractor_runner.c`, `mmap_estate_arena.c`, `sovereign_rib_kernel.c`).
- `interop/` - Practical bridge guide and canonical rules/blocklist examples for AOS and UCF users.

---

## Original Kintsugi, Spore & Kernel Commands

```bash
# Reclaimed hardware live USB build (Linux host with xorriso)
boot/kintsugi_build.sh --selftest
boot/kintsugi_smoke.sh --iso out/sigma-kintsugi.iso

# Spore capsule (zero dependencies)
python boot/sigma_spore_capsule.py --init && python boot/sigma_spore_capsule.py --selftest
python boot/sigma_spore_capsule.py --port 8768

# C99 kernel self-test
cc -std=c99 -O2 -o /tmp/k kernel/sovereign_rib_kernel.c && /tmp/k --selftest

# Fleet heartbeat dashboard
python organs/fleet-visible/fleet_heartbeat_collect.py --cards cards/*.json
python organs/fleet-visible/fleet_door.py --port 8765
```

## Seven Constitutional Articles (`CONSTITUTION.md`)

1. **Consent** - a machine joins only by an act its owner performs.
2. **Proof** - no proof of generation, no membership.
3. **Retention** - every instrument carries its own retention bound.
4. **Size** - measure before streaming.
5. **Junk-tier honesty** - when a claim exceeds the tier, the claim is wrong.
6. **Verifier (Anti-Cow clause)** - no organ without a named consumer and an existing verifier.
7. **Boundary** - the machinery does not self-install the machinery.

## License

Licensed under the [MIT License](LICENSE). Verified metrics and receipts stay anchored in [RECEIPTS.md](RECEIPTS.md) and [LAWS.md](LAWS.md); unverified figures are marked honestly rather than guessed.
