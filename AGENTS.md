# SIGMA-OS Agent Instructions (`AGENTS.md`)

Read `llms.txt`, `CONSTITUTION.md`, and `CONTRIBUTING.md` before making edits.

## Hard Laws for Any Coding Agent (`codex`, `claude`, `opencode`, `gemini`)

1. **Never commit or push straight to `main`.** Work on an isolated branch or worktree (`auto/codex-*`). Only the human Owner merges into `main`.
2. **Pure stdlib + compact modules.** New Python organs must use only the Python standard library and stay at or under `350` lines per file.
3. **Anti-Cow verifier rule.** Every new module or organ requires a named consumer and a cold `pytest` test file (zero network calls, zero live API keys).
4. **Strict OPSEC hygiene.** Zero secrets, `.env` values, operator home directory paths, live Tailscale IPs, or private hostnames.
5. **Typography law.** Zero em-dashes or en-dashes in docs or Python files (use `-`, `:`, or `--`).
6. **Mandatory release gate before completion.** Run:
   ```bash
   python organs/babelfish-protocol/babelfish.py mint --repo . --out babelfish.png
   python verify_seed.py --write-manifest
   python verify_seed.py
   ```
   All four checks (`MANIFEST`, `BABELFISH`, `RELEASE-GATE`, `PYTEST`) must exit `0`.
7. **Honesty labels.** Mark unverified claims `[UNKNOWN]` and report exact observed test results only.
