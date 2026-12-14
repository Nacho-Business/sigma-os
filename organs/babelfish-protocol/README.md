# babelfish-protocol

**Invariant:** a single portable fish image (`babelfish.png`) bridges Tier-0 vision-LLM onboarding ("stick this image of a fish in your chat bot") with Tier-1 integrity verification (`sigma_babelfish_v1` PNG `tEXt` chunk + `sigma_grow_py_v1` `zTXt` bootstrapper). The Babel fish translates; it never captures authority (`Awaken, don't capture`).

**Trust boundary:** PNG CRCs, `grow_sha256`, and Merkle roots verify structural integrity and correspondence against the source tree. They are checksum/hash correspondence checks, NOT cryptographic publisher signatures: always inspect source and obtain independent commit/hash confirmation before executing an extracted `mag_grow.py` payload.

**Falsifier:** any path where tampering with the embedded PNG chunks passes `decode`/`extract-grow`/`verify`, mutating any repo source file still matches the anchored Merkle root, or a corrupted Steiner multiproof passes `verify_multiproof`.

**Consumer:** external vision chatbots (Tier 0) and local/CI Python verification (`babelfish.py decode` / `verify`, zero third-party deps).
**Verifier:** `test_babelfish.py`, `test_mag_grow.py`, `test_codex_auto_update.py` (`pytest`).
