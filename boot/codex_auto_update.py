#!/usr/bin/env python3
"""codex_auto_update.py - gated Codex CLI worktree branch + PR auto-updater.

Runs Codex CLI inside a temporary git worktree on an isolated feature branch
(passing babelfish.png when present), validates changes via babelfish mint +
verify_seed.py, commits only on green gate, and optionally pushes + opens a PR.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

LOG_NAME = "codex_auto_update_log.jsonl"
LOCK_NAME = "codex_auto_update.lock"
OFF_NAME = "codex_auto_update.off"


def find_codex_bin() -> str | None:
    env_override = os.environ.get("CODEX_BIN", "").strip()
    if env_override and Path(env_override).is_file():
        return env_override
    on_path = shutil.which("codex")
    if on_path:
        return on_path
    local_app = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app:
        for rel in ("hermes/node/codex.cmd", "hermes/node/codex"):
            cand = Path(local_app) / rel
            if cand.is_file():
                return str(cand)
    return None


def find_gh_bin() -> str | None:
    env_override = os.environ.get("GH_BIN", "").strip()
    if env_override and Path(env_override).is_file():
        return env_override
    on_path = shutil.which("gh")
    if on_path:
        return on_path
    local_app = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app:
        cand = Path(local_app) / "Microsoft/WinGet/Packages/GitHub.cli_Microsoft.Winget.Source_8wekyb3d8bbwe/bin/gh.exe"
        if cand.is_file():
            return str(cand)
    return None


def build_codex_command(
    codex_bin: str,
    worktree: Path,
    prompt: str,
    *,
    model: str | None = None,
    image_path: Path | None = None,
    use_stdin: bool = True,
) -> list[str]:
    """Build bounded non-interactive `codex exec` command inside worktree."""
    cmd = [codex_bin, "exec", "--cd", str(worktree), "--sandbox", "workspace-write", "--ephemeral"]
    if image_path and image_path.is_file():
        cmd.extend(["--image", str(image_path)])
    if model:
        cmd.extend(["--model", model])
    cmd.append("-" if use_stdin else prompt)
    return cmd


def _wrap_prompt(task: str) -> str:
    return (
        "Follow AGENTS.md strictly (pure Python stdlib, <=350 lines/file, zero secrets/personal paths, "
        "zero em-dashes, keep tests cold). Do not run git push or edit main directly.\n\n"
        f"TASK:\n{task.strip()}"
    )


def _append_receipt(log_path: Path, row: dict[str, Any]) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")


def _acquire_lock(lock_path: Path) -> None:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.write(fd, json.dumps({"pid": os.getpid(), "ts": datetime.now(timezone.utc).isoformat(timespec="seconds")}).encode("utf-8"))
    finally:
        os.close(fd)


def _run_subprocess(
    cmd: list[str],
    cwd: Path,
    timeout: int = 300,
    stdin_text: str | None = None,
) -> subprocess.CompletedProcess[str]:
    kwargs: dict[str, Any] = {
        "cwd": str(cwd),
        "capture_output": True,
        "text": True,
        "timeout": timeout,
    }
    if stdin_text is not None:
        kwargs["input"] = stdin_text
    else:
        kwargs["stdin"] = subprocess.DEVNULL
    return subprocess.run(cmd, **kwargs)


def _default_gate_runner(worktree: Path, python_bin: str) -> tuple[bool, str]:
    steps = [
        [python_bin, "organs/babelfish-protocol/babelfish.py", "mint", "--repo", ".", "--out", "babelfish.png"],
        [python_bin, "verify_seed.py", "--write-manifest"],
        [python_bin, "verify_seed.py"],
    ]
    logs: list[str] = []
    for cmd in steps:
        proc = _run_subprocess(cmd, worktree, timeout=240)
        logs.append(f"{' '.join(cmd[:2])}: rc={proc.returncode}")
        if proc.returncode != 0:
            tail = (proc.stdout + "\n" + proc.stderr).strip().splitlines()[-8:]
            return False, "; ".join(logs) + " | " + " / ".join(tail)
    return True, "; ".join(logs)


def status_report(repo_root: Path) -> dict[str, Any]:
    var_dir = repo_root / "var"
    log_path = var_dir / LOG_NAME
    recent: list[dict[str, Any]] = []
    if log_path.is_file():
        lines = [ln for ln in log_path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
        for ln in lines[-5:]:
            try:
                recent.append(json.loads(ln))
            except json.JSONDecodeError:
                continue
    return {
        "repo": str(repo_root),
        "codex_bin": find_codex_bin(),
        "gh_bin": find_gh_bin(),
        "babelfish_present": (repo_root / "babelfish.png").is_file(),
        "paused_by_off_switch": (var_dir / OFF_NAME).is_file(),
        "lock_active": (var_dir / LOCK_NAME).is_file(),
        "recent_receipts": recent,
    }


def _cleanup_worktree(git_bin: str, repo_root: Path, wt_dir: Path, branch: str, *, delete_branch: bool) -> None:
    if wt_dir.exists():
        _run_subprocess([git_bin, "-C", str(repo_root), "worktree", "remove", "--force", str(wt_dir)], repo_root, timeout=30)
    if delete_branch:
        _run_subprocess([git_bin, "-C", str(repo_root), "branch", "-D", branch], repo_root, timeout=30)


def run_auto_update(
    repo_root: Path,
    task: str,
    *,
    dry_run: bool = True,
    open_pr: bool = False,
    remote: str = "fork",
    upstream_repo: str = "Nacho-Business/sigma-os",
    fork_owner: str = "",
    model: str | None = None,
    python_bin: str = sys.executable,
    git_bin: str = "git",
    codex_bin: str | None = None,
    codex_runner: Callable[[list[str], Path], tuple[int, str]] | None = None,
    gate_runner: Callable[[Path, str], tuple[bool, str]] | None = None,
    keep_failed: bool = False,
) -> dict[str, Any]:
    """Run gated Codex branch update inside isolated worktree."""
    var_dir = repo_root / "var"
    if (var_dir / OFF_NAME).is_file():
        return {"status": "paused", "exit_code": 0, "reason": f"off-switch present: {OFF_NAME}"}

    ts_slug = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    branch = f"auto/codex-{ts_slug}"
    for seq in range(2, 50):
        chk = _run_subprocess([git_bin, "-C", str(repo_root), "rev-parse", "--verify", branch], repo_root, timeout=10)
        if chk.returncode != 0:
            break
        branch = f"auto/codex-{ts_slug}-{seq}"
    wt_dir = var_dir / "worktrees" / branch.replace("/", "_")
    resolved_codex = codex_bin or find_codex_bin() or "codex"
    img = repo_root / "babelfish.png"
    cmd_preview = build_codex_command(resolved_codex, wt_dir, _wrap_prompt(task), model=model, image_path=img if img.is_file() else None)

    if dry_run:
        return {
            "status": "dry_run",
            "exit_code": 0,
            "branch": branch,
            "worktree": str(wt_dir),
            "codex_cmd": cmd_preview,
            "open_pr": open_pr,
            "gates": ["babelfish mint", "verify_seed --write-manifest", "verify_seed"],
        }

    dirty = _run_subprocess([git_bin, "-C", str(repo_root), "status", "--porcelain", "--", ".", ":(exclude)var"], repo_root, timeout=15)
    if dirty.returncode != 0 or dirty.stdout.strip():
        return {"status": "refused", "exit_code": 1, "reason": "main working tree must be clean before worktree run"}

    lock_path = var_dir / LOCK_NAME
    try:
        _acquire_lock(lock_path)
    except FileExistsError:
        return {"status": "locked", "exit_code": 1, "reason": f"lock held: {lock_path.name}"}

    log_path = var_dir / LOG_NAME
    try:
        wt_dir.parent.mkdir(parents=True, exist_ok=True)
        add_wt = _run_subprocess([git_bin, "-C", str(repo_root), "worktree", "add", "-b", branch, str(wt_dir), "HEAD"], repo_root, timeout=30)
        if add_wt.returncode != 0:
            return {"status": "error", "exit_code": 1, "reason": add_wt.stderr.strip() or add_wt.stdout.strip()}

        wt_img = wt_dir / "babelfish.png"
        wrapped = _wrap_prompt(task)
        codex_cmd = build_codex_command(resolved_codex, wt_dir, wrapped, model=model, image_path=wt_img if wt_img.is_file() else None, use_stdin=True)
        if codex_runner is not None:
            c_rc, c_out = codex_runner(codex_cmd, wt_dir)
        else:
            proc = _run_subprocess(codex_cmd, wt_dir, timeout=600, stdin_text=wrapped)
            c_rc, c_out = proc.returncode, (proc.stdout + "\n" + proc.stderr).strip()

        if c_rc != 0:
            _append_receipt(log_path, {"ts": ts_slug, "branch": branch, "status": "codex_failed", "rc": c_rc})
            if not keep_failed:
                _cleanup_worktree(git_bin, repo_root, wt_dir, branch, delete_branch=True)
            return {"status": "codex_failed", "exit_code": 1, "branch": branch, "detail": c_out[-400:]}

        wt_dirty = _run_subprocess([git_bin, "-C", str(wt_dir), "status", "--porcelain"], wt_dir, timeout=15)
        if not wt_dirty.stdout.strip():
            _cleanup_worktree(git_bin, repo_root, wt_dir, branch, delete_branch=True)
            _append_receipt(log_path, {"ts": ts_slug, "branch": branch, "status": "no_change"})
            return {"status": "no_change", "exit_code": 0, "branch": branch}

        gate_ok, gate_msg = (gate_runner or _default_gate_runner)(wt_dir, python_bin)
        if not gate_ok:
            _append_receipt(log_path, {"ts": ts_slug, "branch": branch, "status": "gate_failed", "detail": gate_msg})
            if not keep_failed:
                _cleanup_worktree(git_bin, repo_root, wt_dir, branch, delete_branch=True)
            return {"status": "gate_failed", "exit_code": 1, "branch": branch, "detail": gate_msg}

        _run_subprocess([git_bin, "-C", str(wt_dir), "add", "-A"], wt_dir, timeout=30)
        cm = _run_subprocess(
            [git_bin, "-C", str(wt_dir), "-c", "user.name=sigma-os", "-c", "user.email=sigma-os@users.noreply.github.com", "commit", "-m", f"Auto-update ({branch}): {task.splitlines()[0][:68]}"],
            wt_dir,
            timeout=30,
        )
        if cm.returncode != 0:
            return {"status": "commit_failed", "exit_code": 1, "detail": cm.stderr.strip()}

        sha = _run_subprocess([git_bin, "-C", str(wt_dir), "rev-parse", "HEAD"], wt_dir, timeout=15).stdout.strip()
        pr_url = None
        if open_pr:
            push = _run_subprocess([git_bin, "-C", str(wt_dir), "push", remote, branch], wt_dir, timeout=60)
            if push.returncode != 0:
                return {"status": "push_failed", "exit_code": 1, "branch": branch, "sha": sha, "detail": push.stderr.strip()}
            gh_bin = find_gh_bin()
            if gh_bin:
                head_ref = f"{fork_owner}:{branch}" if fork_owner else branch
                pr_proc = _run_subprocess(
                    [gh_bin, "pr", "create", "--repo", upstream_repo, "--head", head_ref, "--base", "main", "--title", f"Auto-update ({branch})", "--body", f"Automated gated Codex update (`{sha[:7]}`).\n\n- `verify_seed.py`: PASS"],
                    wt_dir,
                    timeout=30,
                )
                if pr_proc.returncode == 0:
                    pr_url = pr_proc.stdout.strip().splitlines()[-1]

        _cleanup_worktree(git_bin, repo_root, wt_dir, branch, delete_branch=False)
        receipt = {"ts": ts_slug, "branch": branch, "sha": sha, "status": "passed", "pr_url": pr_url}
        _append_receipt(log_path, receipt)
        return {"status": "passed", "exit_code": 0, "branch": branch, "sha": sha, "pr_url": pr_url, "gate": gate_msg}
    finally:
        lock_path.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="codex-auto-update", description="Gated Codex worktree auto-updater for SIGMA-OS.")
    ap.add_argument("--repo", type=Path, default=Path("."))
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--task", default="")
    ap.add_argument("--task-file", type=Path)
    ap.add_argument("--dry-run", action="store_true", help="Plan only without writing (default).")
    ap.add_argument("--run", action="store_true", help="Execute Codex in isolated worktree + run full release gate.")
    ap.add_argument("--open-pr", action="store_true", help="Push green branch and open PR.")
    ap.add_argument("--remote", default="fork")
    ap.add_argument("--upstream", default="Nacho-Business/sigma-os")
    ap.add_argument("--fork-owner", default="NachoBusiness17")
    ap.add_argument("--model", default=None)
    ap.add_argument("--keep-failed", action="store_true")
    ap.add_argument("--json", action="store_true", dest="as_json")
    args = ap.parse_args(argv)

    repo = args.repo.resolve()
    if args.status:
        print(json.dumps(status_report(repo), indent=2))
        return 0
    task = args.task_file.read_text(encoding="utf-8") if args.task_file else args.task
    if not task.strip():
        ap.error("--task or --task-file is required unless --status is set")
    res = run_auto_update(
        repo,
        task,
        dry_run=not args.run,
        open_pr=args.open_pr,
        remote=args.remote,
        upstream_repo=args.upstream,
        fork_owner=args.fork_owner,
        model=args.model,
        keep_failed=args.keep_failed,
    )
    print(json.dumps(res, indent=2))
    return int(res["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
