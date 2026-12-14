# config-sealed

**Invariant:** configs and agent profile directories never drift silently against their accepted register or optional `--expected-file` inventory. Every tracked file is hashed in line-ending-normalized (`CRLF -> LF`) form.

**Trust boundary (important):** a SHA-256 register provides integrity/drift comparison, not cryptographic publisher authenticity or digital signatures. Protect the accepted `.config_seal.json` baseline independently (e.g. git/review controls) and require owner review for `update --by --note`.

**Falsifier:** any path where a modified byte, missing file, missing expected inventory entry, new unsealed file, or CRLF/LF mismatch passes `verify` silently.

**Consumer:** operators, CI pipelines, and hub bots sealing `fleet/` configs or AOS-style bot profile folders.
**Verifier:** `test_config_seal.py` (`pytest`).
