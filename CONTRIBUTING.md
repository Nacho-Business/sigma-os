# Contributing to SIGMA-OS

This contributor contract follows an owner-led, capability-neutral governance model compatible with the Universal Contributor Framework (UCF) and AOS change-control rules.

## Authority & Capability Separation

1. **Human Owner authority:** The repository Owner retains final authority over architecture, acceptance, releases, merges, and access changes.
2. **Capability != permission:** Having write tools, shell access, or API tokens never implies permission to push, publish, deploy, or change access.
3. **Separate action gates:** Treat `Read`, `Draft`, `Local artifact`, `Branch write`, `Open PR/Issue`, `Merge`, `Publish`, `Deploy`, and `Access change` as distinct authorizations.
4. **No-change outcomes are valid:** A careful review or audit that recommends no change is a valid result. Do not manufacture churn just to appear active.

## Evidence Labels

Mark claims clearly whenever evidence confidence matters:

- `VERIFIED` - directly checked against an inspected source or executed test.
- `USER-REPORTED` - stated by a human operator, not independently re-run here.
- `INFERRED` - reasoned deduction from verified facts.
- `ASSUMPTION` - unconfirmed working premise.
- `UNKNOWN` - not established; do not guess.
- `DISPUTED` - conflicting records or test results exist.

Never claim a test ran, a file was inspected, or a gate passed unless you directly observed it.

## Two Change Lanes

### Small-Fix Fast Path (AOS Pattern)
Changes of **3 files or fewer** and **under ~50 changed lines**, with **zero changes** to secrets, keys, network endpoints, schemas, auth/consent logic, or CI gates:
- Requires 1 targeted test pass + `python verify_seed.py` green + Owner merge approval.

### Standard Organ / Architecture PR
Changes touching organs, invariants, security boundaries, or release packaging must satisfy every rule below:
- **Named consumer + named verifier** (`Anti-Cow` clause from `CONSTITUTION.md`).
- **Tests run cold** with zero live secrets, zero network calls, and zero local operator paths.
- **Pass full seed verification:** `python verify_seed.py` exits `0` (manifest integrity + release gate + full `pytest organs -q`).
- **Keep `llms.txt` current** if any organ, boot step, or verification command changed.
- **No em-dashes** in operational docs or retention/gate artifacts (use ` - ` or `--`).
