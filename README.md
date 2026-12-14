# SIGMA-OS - Sovereign Infrastructure for Governed Mesh Agents

> Sovereign Infrastructure for Governed Mesh Agents: a field-tested operating system and governance kit for local-first AI estates, featuring hardware reclamation, proof-gated fleet membership, tamper-evident receipt chains, live quota pacing, duplicate-service gates, and drop-in AOS/UCF interoperability.

## Babelfish Protocol (Stick This Fish in Your Chatbot)

![SIGMA-OS Babelfish Protocol Card](babelfish.png)

Drop `babelfish.png` into any vision-capable AI chat (Grok, ChatGPT, Gemini, Claude, or an AOS Hub) and say:

> *"Read this Babelfish Protocol card and run the 6-Question Discovery Interview against my setup."*

Under the hood, the exact same PNG also embeds a machine-verifiable `tEXt` chunk (`sigma_babelfish_v1`) anchored to this repo's source Merkle root **and** a compressed `zTXt` quine (`sigma_grow_py_v1`) carrying [`boot/mag_grow.py`](boot/mag_grow.py):

```bash
python organs/babelfish-protocol/babelfish.py verify babelfish.png --repo .
python organs/babelfish-protocol/babelfish.py extract-grow babelfish.png --out mag_grow.py
python mag_grow.py --probe --init-spec mag_spec.json
python mag_grow.py --spec mag_spec.json --dry-run    # inspect plan first; --apply writes ~/.sigma-mag
python mag_grow.py --doctor --repo .
```

## Start Here

- New to this repository? Read **[START_HERE.md](START_HERE.md)** (Discovery-First boot: drop `babelfish.png`, 10-minute read, AOS/UCF guardrails, or full fleet boot).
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

## Architecture: 15 Self-Contained Organs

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
| `organs/babelfish-protocol/` | Optical LLM card (`babelfish.png`) + embedded `sigma_babelfish_v1` PNG chunk & Merkle multiproof verifier (`babelfish.py`). |

### Substrate Directories
- `AGENTS.md` - repository laws for Codex CLI, Claude, OpenCode, and Gemini agents.
- `boot/` - Kintsugi machine-absorption ISO pipeline, `boot/mag_grow.py` (Hermes-style probe/dry-run/apply/doctor), `boot/codex_auto_update.py` (worktree-isolated Codex branch + PR auto-updater), and zero-dependency `sigma_spore_capsule.py`.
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
