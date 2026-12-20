# START HERE - SIGMA-OS (Sovereign Infrastructure for Governed Mesh Agents)

## First quest - Bring one export home

Save a copy of one export in a local folder you control. Use the provider's export controls or choose files you already own. From a SIGMA-OS checkout:

```bash
python organs/babelfish-protocol/local_inventory.py "my-exports"
```

The round closes when the inventory finds a recognized export or document format. You get the count, size, and formats from filesystem metadata. An empty folder keeps the quest open. A ZIP counts as one archive. Use `--json` if you want to keep a structured summary with your copy.

Choose your next move after seeing the result. Keep the export offline, bring home another one, or map the agents you want to use. The inventory runs with standard-library Python and needs only the directory you choose.

This Sovereign Infrastructure for Governed Mesh Agents seed is designed for two kinds of builders:

1. People running a **chat-hub / specialist-bot system** (such as AdventureNLearn's AOS or UCF setups) who want deterministic, code-enforced guardrails without giving up their hub-and-spoke workflow or `YES` approval model.
2. People growing an **autonomous multi-device sovereign fleet** across reclaimed hardware, local models, and free/budget API lanes.

## Discovery Interview (Answer Before Installing Everything)

Inspired by AOS `Roster Law`'s Discovery-First rule, do not blindly mirror someone else's topology. Map these six questions to your setup first:

1. **Coordination shape:** Single chat Hub + specialist bots, scripted DAG, or autonomous worker queue?
2. **Approval strictness:** Explicit owner tap-card/chat `YES` per external action, or scoped autonomous rules?
3. **Host OS & isolation:** Single shared host (needs OS permissions / `chmod 700` or containers for private data) or multiple devices?
4. **Compute & quota windows:** Weekly subscription caps (e.g., 5h/weekly windows), free API tiers, paid fallback, or local Ollama?
5. **Existing agent lineup:** How many active bots/roles do you run, and where are their profiles/configs stored?
6. **Public vs. private boundary:** Which directories, catalogs, or personal records must *never* cross into public PRs or releases?

---

## Pick Your Door

### Door -1 - Stick This Fish in Your Chatbot (Zero Install)
Download **[babelfish.png](babelfish.png)** and attach it to any vision-capable chat session (Grok, ChatGPT, Gemini, Claude, or an AOS Hub). Ask: *"Read this Babelfish Protocol card and run the Discovery Interview for my setup."*
If you have Python locally, verify and grow directly from the fish PNG (`zTXt` quine -> [`boot/mag_grow.py`](boot/mag_grow.py)):
- `python organs/babelfish-protocol/babelfish.py verify babelfish.png --repo .`
- `python organs/babelfish-protocol/babelfish.py extract-grow babelfish.png --out mag_grow.py`
- `python mag_grow.py --init-spec mag_spec.json` probes the host and writes the starter spec.
- `python mag_grow.py --spec mag_spec.json --dry-run` previews the changes. Pass `--apply` once you approve the plan, then run `python mag_grow.py --doctor --repo .`.

### Door 0 - Ten Minutes, Install Nothing
Read in order:
1. [README.md](README.md) - the seven articles and full 15-organ map.
2. [CONSTITUTION.md](CONSTITUTION.md) and [LAWS.md](LAWS.md) - why every organ exists and how falsifiers work.
3. [llms.txt](llms.txt) - concise machine/agent index of every module and verification command.

### Door 1 - Using SIGMA-OS Underneath AOS or UCF (Drop-In Guardrails)
Keep your existing Hub bot, your specialist bots, and your tap-card `YES` gate. Drop our deterministic checks underneath as local CLI gates before push, merge, or rollover:

- **Eliminate profile rule drift:** `python organs/aos-bridge/profile_drift_lint.py --canonical interop/examples/aos_canonical_rules.json --profiles-dir <your-profiles>`
- **Seal bot profiles & configs:** `python organs/config-sealed/config_seal.py --dir <your-profiles> --exts .md .json update --by hub --note "baseline"`
- **Enforce public release gate before push:** `python organs/aos-bridge/public_release_gate.py --root <repo> --blocklist-file interop/examples/aos_private_blocklist.txt`
- **Track weekly quota before Friday lockouts:** adapt `organs/quota-paced/quota_pacer.py` (deduped 50/80/95% tripwires).

Full guide: [interop/AOS_INTEROP.md](interop/AOS_INTEROP.md).

### Door 2 - Full Fleet & Autonomous Organs
```bash
git clone https://github.com/Nacho-Business/sigma-os.git && cd sigma-os
python -m pytest organs -q
python verify_seed.py
# Optional Codex CLI gated branch + PR auto-updater (runs in isolated worktree):
python boot/codex_auto_update.py --repo . --status
python boot/codex_auto_update.py --repo . --task "Audit docs" --dry-run
```
Then read [boot/README.md](boot/README.md) and [fleet/README.md](fleet/README.md) to enroll reclaimed hardware with explicit consent (`organs/consent-gated-join/`).
