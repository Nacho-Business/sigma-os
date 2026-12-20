# bounded-walk

**Invariant:** estate directory walks run iteratively via `os.scandir` using cached `entry.stat(follow_symlinks=False)`, never descend into symlinks, NTFS reparse points/junctions, or configured prune directories (`.git`, `.venv`, `node_modules`, `__pycache__`, `.cache`, `.lake`, `mirror`, `biography_backup`), and safely skip Windows reserved device names on `relpath`. Rotation cursors use `coprime_step(n, preferred)` so `gcd(n, step) == 1` visits all `n` providers without stranding a subgroup, and cooldown fan-out guards `key is not None` so keyless local seats are never parked by an API `429`.

**Falsifier:** any path where a symlink/reparse directory is descended into, a pruned cache subtree is walked, a reserved device name crashes `relpath`, `gcd(n, coprime_step(n, k)) != 1` for `n >= 1`, or `same_meter_targets` matches `None == None`.

**Consumer:** indexers, session knotters, round-robin dispatchers, and multi-provider cooldown handlers.
**Verifier:** `test_bounded_walk.py` (`pytest`).
