#!/usr/bin/env bash
# SkyNet Signal — start the integrated demo (Core + AI + Voice/PBX + CRM).
# Safe defaults: half-duplex Voice, loopback-only services, existing named volumes.
# Does not build images, generate SIP credentials, or touch foreign processes.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOME_DIR="${HOME:-/home/kate}"
AI_REPO="${SKYNET_AI_REPO:-$HOME_DIR/skynet-ai-v01}"
VOICE_REPO="${SKYNET_VOICE_REPO:-$HOME_DIR/skynet-voice}"
CRM_REPO="${SKYNET_CRM_REPO:-$HOME_DIR/skynet-crm-integration}"
CORE_REPO="${SKYNET_CORE_REPO:-$HOME_DIR/skynet-core-v02}"

CORE_PORT="${CORE_PORT:-8000}"
AI_PORT="${AI_PORT:-8001}"
CRM_PORT="${CRM_PORT:-8080}"
VOICE_HALF_DUPLEX="${SKYNET_VOICE_HALF_DUPLEX:-1}"

STATE_DIR="${SKYNET_STATE_DIR:-${XDG_STATE_HOME:-$HOME_DIR/.local/state}/skynet-signal}"
LOG_DIR="$STATE_DIR/logs"
CRM_PID_FILE="$STATE_DIR/crm.pid"
CRM_LOG="$LOG_DIR/crm.log"
VOICE_ENV="$VOICE_REPO/runtime/voice-linux/voice.env"
AI_ENV="$AI_REPO/.env"
# The duplex mode lives in voice.env so a plain ./start.sh keeps the profile
# chosen for the demo. A variable exported in the shell still wins.
if [ -z "${SKYNET_VOICE_HALF_DUPLEX:-}" ] && [ -f "$VOICE_ENV" ]; then
  VOICE_HALF_DUPLEX="$(sed -n 's/^SKYNET_VOICE_HALF_DUPLEX=//p' "$VOICE_ENV" | tail -1)"
  VOICE_HALF_DUPLEX="${VOICE_HALF_DUPLEX:-1}"
fi

umask 077
mkdir -p "$STATE_DIR" "$LOG_DIR"

say() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

need() { command -v "$1" >/dev/null 2>&1 || die "missing dependency: $1"; }
need docker
need curl
need python

[ -d "$AI_REPO" ] || die "AI repo not found: $AI_REPO"
[ -d "$CORE_REPO" ] || die "Core repo not found: $CORE_REPO"
[ -d "$VOICE_REPO" ] || die "Voice repo not found: $VOICE_REPO"
[ -d "$CRM_REPO" ] || die "CRM repo not found: $CRM_REPO"
[ -f "$AI_REPO/compose.integration.yaml" ] || die "missing $AI_REPO/compose.integration.yaml"
[ -f "$VOICE_REPO/compose.voice-linux.yaml" ] || die "missing $VOICE_REPO/compose.voice-linux.yaml"
[ -f "$AI_ENV" ] || die "missing env file $AI_ENV (create it from the module's env example; do not commit it)"
[ -f "$VOICE_ENV" ] || die "missing env file $VOICE_ENV (run the voice module's init once; do not print or commit it)"
[ -f "$CRM_REPO/serve_crm.py" ] || die "missing $CRM_REPO/serve_crm.py"

docker info >/dev/null 2>&1 || die "Docker daemon is not reachable"

wait_http() {
  local name="$1" url="$2" limit="${3:-90}" i
  for ((i = 0; i < limit; i++)); do
    if curl -fsS -m 2 "$url" >/dev/null 2>&1; then
      say "  $name ready"
      return 0
    fi
    sleep 1
  done
  die "$name did not become ready within ${limit}s ($url)"
}

wait_tcp() {
  local name="$1" port="$2" limit="${3:-180}" i
  for ((i = 0; i < limit; i++)); do
    if python - "$port" <<'PY' >/dev/null 2>&1
import socket, sys
s = socket.create_connection(("127.0.0.1", int(sys.argv[1])), 2)
s.close()
PY
    then
      say "  $name ready"
      return 0
    fi
    sleep 1
  done
  die "$name did not become ready within ${limit}s (port $port)"
}

wait_udp() {
  local name="$1" port="$2" limit="${3:-90}" i
  for ((i = 0; i < limit; i++)); do
    if ss -lunH "sport = :$port" 2>/dev/null | grep -q .; then
      say "  $name ready"
      return 0
    fi
    sleep 1
  done
  die "$name did not start listening within ${limit}s (udp port $port)"
}

check_port_owner() {
  local port="$1" pid
  pid="$(ss -ltnpH "sport = :$port" 2>/dev/null | sed -n 's/.*pid=\([0-9]\+\).*/\1/p' | head -1)"
  if [ -n "$pid" ]; then
    printf '%s\n' "$pid"
  fi
}

say "SkyNet Signal start ($(date -Is))"
say "  Core: $CORE_REPO  AI: $AI_REPO"
say "  Voice: $VOICE_REPO (half_duplex=$VOICE_HALF_DUPLEX)  CRM: $CRM_REPO"

say "[1/4] Core + AI"
(
  cd "$AI_REPO"
  docker compose -f compose.integration.yaml up -d --no-build
)
wait_http "AI" "http://127.0.0.1:$AI_PORT/health" 60
wait_http "Core" "http://127.0.0.1:$CORE_PORT/health/ready" 60

say "[2/4] Voice + PBX"
export SKYNET_VOICE_HALF_DUPLEX="$VOICE_HALF_DUPLEX"
(
  cd "$VOICE_REPO"
  docker compose \
    --env-file "$AI_ENV" \
    --env-file "$VOICE_ENV" \
    -f compose.voice-linux.yaml \
    --profile pbx up -d --no-build
)
wait_tcp "Voice HTTP" 8772 240
wait_udp "Asterisk SIP" 15060 90

say "[3/4] CRM"
if [ -f "$CRM_PID_FILE" ]; then
  old_pid="$(cat "$CRM_PID_FILE" 2>/dev/null || true)"
  if [ -n "$old_pid" ] && kill -0 "$old_pid" 2>/dev/null; then
    old_cwd="$(readlink "/proc/$old_pid/cwd" 2>/dev/null || true)"
    old_cmd="$(tr '\0' ' ' < "/proc/$old_pid/cmdline" 2>/dev/null || true)"
    if [ "$old_cwd" = "$CRM_REPO" ] && [[ "$old_cmd" == *serve_crm.py* ]]; then
      say "  already running (pid $old_pid), not starting a duplicate"
    else
      die "pid file $CRM_PID_FILE points to an unrelated process ($old_pid); refusing to touch it"
    fi
  else
    rm -f "$CRM_PID_FILE"
  fi
fi

if [ ! -f "$CRM_PID_FILE" ]; then
  owner="$(check_port_owner "$CRM_PORT")"
  if [ -n "$owner" ]; then
    owner_cwd="$(readlink "/proc/$owner/cwd" 2>/dev/null || true)"
    owner_cmd="$(tr '\0' ' ' < "/proc/$owner/cmdline" 2>/dev/null || true)"
    if [ "$owner_cwd" = "$CRM_REPO" ] && [[ "$owner_cmd" == *serve_crm.py* ]]; then
      say "  adopting existing CRM server (pid $owner)"
      printf '%s\n' "$owner" >"$CRM_PID_FILE"
    else
      die "port $CRM_PORT is held by an unrelated process (pid $owner, cwd ${owner_cwd:-unknown}); refusing to touch it"
    fi
  else
    (
      cd "$CRM_REPO"
      nohup python serve_crm.py --port "$CRM_PORT" >>"$CRM_LOG" 2>&1 &
      printf '%s\n' "$!" >"$CRM_PID_FILE"
    )
    say "  started pid $(cat "$CRM_PID_FILE"), log $CRM_LOG"
  fi
fi
wait_http "CRM" "http://127.0.0.1:$CRM_PORT/v1/crm/stats" 30
wait_http "CRM manager" "http://127.0.0.1:$CRM_PORT/manager.html" 15

say "[4/4] Health summary"
"$SCRIPT_DIR/status.sh" --quiet || die "status check failed after start"

say "Ready: CRM http://127.0.0.1:$CRM_PORT/ · manager http://127.0.0.1:$CRM_PORT/manager.html"
say "Voice is half-duplex=$VOICE_HALF_DUPLEX. Baresip/microphone is manual; see README.md."
