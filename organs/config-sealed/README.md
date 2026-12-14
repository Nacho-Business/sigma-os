# config-sealed

**Invariant:** configs and agent profile directories never drift silently. Every file under a target directory (default: `fleet/`, `json`/`yaml`/`yml`/`md`) is hashed in line-ending-normalized (`CRLF -> LF`) form into a single register. `verify` fails on any modified, missing, or unsealed file; `update` is a named act requiring `--by WHO --note WHY`.

**Falsifier:** any path where a modified byte, missing file, new unsealed file, or CRLF/LF mismatch passes `verify` silently, or where `update` succeeds without attribution.

**Consumer:** operators, CI pipelines, and hub bots sealing `fleet/` configs or AOS-style bot profile folders.
**Verifier:** `test_config_seal.py` (`pytest`).
