# babelfish-protocol

**Invariant:** both optical and machine onboarding open a preview. The QR and `sigma_load_request_v1` PNG text carry the same fixed request. The existing `sigma_babelfish_v1` text and `sigma_grow_py_v1` compressed bootstrap stay available through the carrier CLI.

**Trust boundary:** PNG CRCs, `grow_sha256`, and Merkle roots verify structural integrity and correspondence against the source tree. They are checksum/hash correspondence checks, NOT cryptographic publisher signatures: always inspect source and obtain independent commit/hash confirmation before executing an extracted `mag_grow.py` payload.

**Falsifier:** any path where tampering with the embedded PNG chunks passes `decode`/`extract-grow`/`verify`, mutating any repo source file still matches the anchored Merkle root, or a corrupted Steiner multiproof passes `verify_multiproof`.

**Consumer:** [Start Here](../../START_HERE.md), vision chat, and the local `onboarding.py` preview.
**Verifier:** `test_onboarding.py`, `test_babelfish.py`, `test_mag_grow.py`, `test_codex_auto_update.py` (`pytest`).
