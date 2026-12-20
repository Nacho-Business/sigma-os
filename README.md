# SIGMA-OS - Sovereign Infrastructure for Governed Mesh Agents

**Take your data home. See what you have before you set anything up.**

Your first quest is to bring one export home. Use the app's export option, or start with notes and files you already have. Put a copy in a folder you control and run this from a local SIGMA-OS checkout:

```bash
python organs/babelfish-protocol/local_inventory.py "my-exports"
```

You get a count, total size, and format breakdown. The inventory runs offline using file metadata. Keep the copy, then choose what you want to do with it.

SIGMA-OS is a local-first toolkit for adding approval checks, quota tracking, configuration seals, and verifiable receipts to an existing agent setup. It can sit under an AOS or UCF chat hub or help you build a fleet across your own devices and providers.

## Start Here

- Keep exploring your local setup, or ask BabelFish about your agents and privacy boundaries. [Discovery guide](START_HERE.md)
- Add local checks to an existing AOS or UCF hub. [Interop guide](interop/AOS_INTEROP.md)
- Review changes and contribute to SIGMA-OS. [Contributor guide](CONTRIBUTING.md) · [Agent index](llms.txt)

## Babelfish Protocol (Stick This Fish in Your Chatbot)

![SIGMA-OS Babelfish Protocol Card](babelfish.png)

For optional chat discovery, attach the card and ask, "What can I do with the agents and devices I already have? Ask before suggesting changes." Share the inventory totals if they help.

The original PNG carries discovery prompts, metadata tied to the checkout, and a copy of the bootstrap script. From a trusted checkout, verify the card and preview the local setup:

```bash
python organs/babelfish-protocol/babelfish.py verify babelfish.png --repo .
python boot/mag_grow.py --init-spec mag_spec.json
python boot/mag_grow.py --spec mag_spec.json --dry-run
```

Review the spec and the listed changes. When you approve the plan, run it with `--apply`. Then use `python boot/mag_grow.py --doctor --repo .` to check the resulting configuration and seal.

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
