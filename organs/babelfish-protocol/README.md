# babelfish-protocol

**Invariant:** a single portable fish image (`babelfish.png`) bridges Tier-0 vision-LLM onboarding ("stick this image of a fish in your chat bot") with Tier-1 cryptographic/Merkle verification (`sigma_babelfish_v1` PNG `tEXt` chunk). The Babel fish translates; it never captures authority (`Awaken, don't capture`).

**Falsifier:** any path where tampering with the embedded PNG chunk passes `decode`/`verify`, mutating any repo source file still matches the anchored Merkle root, or a corrupted Steiner multiproof passes `verify_multiproof`.

**Consumer:** external vision chatbots (Tier 0) and local/CI Python verification (`babelfish.py decode` / `verify`, zero third-party deps).
**Verifier:** `test_babelfish.py` (`pytest`).
