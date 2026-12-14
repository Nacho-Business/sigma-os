#!/usr/bin/env bash
# mag_relight_gate.sh - decoupled, checksum-pinned relight gate for Linux lung boxes.
#
# Defaults to --dry-run (reads prerequisites and prints planned steps; mutates nothing).
# Requires explicit --apply plus opt-in flags (--install-deps, --pull-models, --init-git).
# Never performs automatic whole-tree git staging (`git add -A`) or commits.
set -euo pipefail
cd "$(dirname "$0")/.." || { echo "FATAL: run from inside the repo"; exit 2; }

APPLY=0
DO_INSTALL_DEPS=0
DO_PULL_MODELS=0
DO_INIT_GIT=0
MODELS="gemma:2b nomic-embed-text deepseek-r1:1.5b"

while [ "$#" -gt 0 ]; do
    case "$1" in
        --dry-run) APPLY=0 ;;
        --apply) APPLY=1 ;;
        --install-deps) DO_INSTALL_DEPS=1 ;;
        --pull-models) DO_PULL_MODELS=1 ;;
        --init-git) DO_INIT_GIT=1 ;;
        --models) shift; MODELS="${1:-$MODELS}" ;;
        -h|--help)
            cat <<'USAGE'
Usage: boot/mag_relight_gate.sh [--dry-run | --apply] [--install-deps] [--pull-models] [--init-git] [--models "..."]

Defaults to --dry-run. Host modifications require --apply and explicit phase flags:
  --install-deps  Create .venv and install pyyaml (if bootstrapping pip, GET_PIP_SHA256 is REQUIRED).
  --pull-models   Pull missing Ollama models ($MODELS).
  --init-git      Run `git init -b main` if .git is missing (never runs git add -A or commit).
USAGE
            exit 0
            ;;
        *) echo "FATAL: unknown argument: $1" >&2; exit 2 ;;
    esac
    shift
done

log() { echo "[relight $(date -u +%FT%TZ)] $*"; }
fail() { log "FATAL: $*"; exit 1; }

[ -f README.md ] || fail "README.md missing - run from sigma-os repo root"
[ -f fleet/providers.yaml ] || fail "fleet/providers.yaml missing - not a sigma-os tree"
[ -f LAWS.md ] || fail "LAWS.md missing"

if [ "$APPLY" -eq 0 ]; then
    log "DRY-RUN: repo tree verified (zero files modified, zero downloads, zero git writes)."
    log "DRY-RUN planned steps when --apply is supplied:"
    log "  1. preflight: check ollama reachable at http://127.0.0.1:11434/api/version"
    [ "$DO_PULL_MODELS" -eq 1 ] && log "  2. pull-models (--pull-models): $MODELS" || log "  2. pull-models: skipped (pass --pull-models)"
    if [ "$DO_INSTALL_DEPS" -eq 1 ]; then
        log "  3. install-deps (--install-deps): venv + pyyaml (requires GET_PIP_SHA256 if pip missing)"
    else
        log "  3. install-deps: skipped (pass --install-deps)"
    fi
    [ "$DO_INIT_GIT" -eq 1 ] && log "  4. init-git (--init-git): git init -b main only (no auto add/commit)" || log "  4. init-git: skipped (pass --init-git)"
    log "  5. gate probe: .venv/bin/python organs/consent-gated-join/mag_introduce.py"
    exit 0
fi

# ---- 1. dependency / pip bootstrap (opt-in, fail-closed without SHA-256) -------------
if [ "$DO_INSTALL_DEPS" -eq 1 ]; then
    if [ ! -x .venv/bin/python ]; then
        python3 -m venv --without-pip .venv || fail "venv skeleton failed"
        log "venv skeleton created (--without-pip)"
    fi
    if [ ! -x .venv/bin/pip ]; then
        GET_PIP_SHA256="${GET_PIP_SHA256:-}"
        if [ -z "$GET_PIP_SHA256" ]; then
            fail "GET_PIP_SHA256 is required to fetch get-pip.py (unpinned bootstrap refused)"
        fi
        TMP_PIP="$(mktemp /tmp/get-pip.XXXXXX.py)"
        trap 'rm -f "$TMP_PIP"' EXIT
        wget -qO "$TMP_PIP" https://bootstrap.pypa.io/get-pip.py || fail "get-pip.py fetch failed"
        echo "$GET_PIP_SHA256  $TMP_PIP" | sha256sum -c - >/dev/null 2>&1 \
            || fail "get-pip.py sha256 MISMATCH against $GET_PIP_SHA256; refusing pip bootstrap"
        ./.venv/bin/python "$TMP_PIP" -q || fail "pip bootstrap failed"
    fi
    ./.venv/bin/pip install -q pyyaml || fail "pyyaml install failed"
    log "deps installed (pyyaml)"
fi

# ---- 2. optional git repo init (explicitly no automatic add/commit) ------------------
if [ "$DO_INIT_GIT" -eq 1 ] && [ ! -d .git ]; then
    git init -q -b main || fail "git init failed"
    log "initialized empty .git on main (review files manually before staging/committing)"
fi

# ---- 3. ollama preflight & opt-in model pulls ----------------------------------------
wget -qO- http://127.0.0.1:11434/api/version >/dev/null 2>&1 \
    || fail "ollama not reachable on 11434 - complete runtime install first"
export PATH="$HOME/.local/bin:$PATH"
if [ "$DO_PULL_MODELS" -eq 1 ]; then
    for m in $MODELS; do
        ollama list 2>/dev/null | grep -q "${m%%:*}" || ollama pull "$m" || fail "model pull failed: $m"
    done
    log "models present: $(ollama list 2>/dev/null | tail -n +2 | wc -l)"
fi

# ---- 4. generation proof introduction gate -------------------------------------------
PY_BIN=".venv/bin/python"
[ -x "$PY_BIN" ] || PY_BIN="$(command -v python3)"
"$PY_BIN" organs/consent-gated-join/mag_introduce.py
GATE=$?
log "gate exit $GATE"
exit "$GATE"
