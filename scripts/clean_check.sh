#!/usr/bin/env bash
# Clean-machine check: clone the repo fresh (no .env), build, start, and verify
# the organiser checks. Run before every push and before submitting.
#
# Usage:
#   scripts/clean_check.sh                    # clone the public GitHub repo
#   scripts/clean_check.sh .                  # clone this working copy's committed HEAD
#   KEYS_FILE=~/birbal.env scripts/clean_check.sh   # also run with real keys (step 6)
set -euo pipefail

REPO="${1:-https://github.com/ArnabhS/birbal.git}"
PROJECT="birbal-clean-check"
PORT=3000
WORKDIR="$(mktemp -d)"

log()  { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
fail() { printf '\n\033[31mFAIL: %s\033[0m\n' "$*"; exit 1; }

compose() { docker compose -p "$PROJECT" "$@"; }

cleanup() {
  (cd "$WORKDIR/repo" 2>/dev/null && compose down -v >/dev/null 2>&1) || true
  rm -rf "$WORKDIR"
}
trap cleanup EXIT

if lsof -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  fail "port $PORT is already in use; stop the dev container first (docker compose down)"
fi

log "1. Cloning $REPO into $WORKDIR/repo (no .env)"
git clone --quiet --depth 1 "$( [ -d "$REPO" ] && echo "file://$(cd "$REPO" && pwd)" || echo "$REPO")" "$WORKDIR/repo"
cd "$WORKDIR/repo"
[ ! -e .env ] || fail ".env is committed to the repo"
[ -f .env.example ] || fail ".env.example is missing"

run_checks() {
  local label="$1" expect_keys="$2"

  log "2. [$label] docker compose up --build -d"
  local started=$SECONDS
  compose up --build -d --quiet-pull
  local ready=""
  for _ in $(seq 1 60); do
    if curl -fsS "localhost:$PORT/api/health" >/dev/null 2>&1; then ready=1; break; fi
    sleep 1
  done
  [ -n "$ready" ] || { compose logs; fail "app did not become healthy"; }
  echo "healthy after $((SECONDS - started))s (includes build)"

  log "3. [$label] main screen and /api/config"
  curl -fsS "localhost:$PORT/" | grep -q "<title>Birbal" || fail "/ does not serve the Birbal page"
  local cfg; cfg="$(curl -fsS "localhost:$PORT/api/config")"
  echo "$cfg"
  if [ "$expect_keys" = "no" ]; then
    echo "$cfg" | grep -q '"wispr":false' || fail "Wispr shows as set with no keys"
    echo "$cfg" | grep -q '"provider":null' || fail "LLM shows as set with no keys"
  fi

  log "4. [$label] pytest inside the container"
  compose exec -T app pytest -q || fail "pytest failed"

  log "5. [$label] manual: open http://localhost:$PORT in Chrome"
  echo "   - click 'play sample conversation' and hear a whisper"
  echo "   - open My deals and see the seed deals"
  if [ -t 0 ]; then read -r -p "   Press Enter when done (Ctrl-C to abort)... "; fi

  compose down -v >/dev/null
}

run_checks "no keys" "no"

if [ -n "${KEYS_FILE:-}" ]; then
  log "6. Repeating with real keys from $KEYS_FILE"
  cp "$KEYS_FILE" .env
  run_checks "with keys" "yes"
  rm -f .env
else
  log "6. Skipped (set KEYS_FILE=path/to/env-with-real-keys to check Wispr Flow and Groq)"
fi

log "7. docker compose down -v (done in cleanup)"
printf '\n\033[32mClean-machine check passed.\033[0m\n'
