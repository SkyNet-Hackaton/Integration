#!/usr/bin/env bash
# SkyNet Signal — stop the integrated demo without deleting data.
# Stops only this stack: the CRM host process recorded in the pid file and the
# Core/AI/Voice/PBX containers. Named volumes (Core DB, voice models) are kept.
set -euo pipefail

HOME_DIR="${HOME:-/home/kate}"
AI_REPO="${SKYNET_AI_REPO:-$HOME_DIR/skynet-ai-v01}"
VOICE_REPO="${SKYNET_VOICE_REPO:-$HOME_DIR/skynet-voice}"
CRM_REPO="${SKYNET_CRM_REPO:-$HOME_DIR/skynet-crm-integration}"
CRM_PORT="${CRM_PORT:-8080}"
STATE_DIR="${SKYNET_STATE_DIR:-${XDG_STATE_HOME:-$HOME_DIR/.local/state}/skynet-signal}"
CRM_PID_FILE="$STATE_DIR/crm.pid"
VOICE_ENV="$VOICE_REPO/runtime/voice-linux/voice.env"
AI_ENV="$AI_REPO/.env"

say() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

command -v docker >/dev/null 2>&1 || die "missing dependency: docker"
[ -f "$AI_REPO/compose.integration.yaml" ] || die "missing $AI_REPO/compose.integration.yaml"
[ -f "$VOICE_REPO/compose.voice-linux.yaml" ] || die "missing $VOICE_REPO/compose.voice-linux.yaml"
[ -f "$AI_ENV" ] || die "missing env file $AI_ENV"
[ -f "$VOICE_ENV" ] || die "missing env file $VOICE_ENV"

say "SkyNet Signal stop ($(date -Is)) — volumes are preserved"

# 1. CRM host process. Verify cwd and cmdline before signalling anything.
pid=""
if [ -f "$CRM_PID_FILE" ]; then
  candidate="$(cat "$CRM_PID_FILE" 2>/dev/null || true)"
  if [ -n "$candidate" ] && kill -0 "$candidate" 2>/dev/null; then
    cwd="$(readlink "/proc/$candidate/cwd" 2>/dev/null || true)"
    cmd="$(tr '\0' ' ' < "/proc/$candidate/cmdline" 2>/dev/null || true)"
    if [ "$cwd" = "$CRM_REPO" ] && [[ "$cmd" == *serve_crm.py* ]]; then
      pid="$candidate"
    else
      die "pid file points to an unrelated process ($candidate); refusing to touch it"
    fi
  else
    say "  removing stale CRM pid file"
    rm -f "$CRM_PID_FILE"
  fi
fi

if [ -z "$pid" ]; then
  owner="$(ss -ltnpH "sport = :$CRM_PORT" 2>/dev/null | sed -n 's/.*pid=\([0-9]\+\).*/\1/p' | head -1)"
  if [ -n "$owner" ]; then
    cwd="$(readlink "/proc/$owner/cwd" 2>/dev/null || true)"
    cmd="$(tr '\0' ' ' < "/proc/$owner/cmdline" 2>/dev/null || true)"
    if [ "$cwd" = "$CRM_REPO" ] && [[ "$cmd" == *serve_crm.py* ]]; then
      say "  adopting untracked CRM server pid $owner"
      pid="$owner"
    else
      die "port $CRM_PORT belongs to an unrelated process ($owner); refusing to touch it"
    fi
  fi
fi

if [ -n "$pid" ]; then
  kill -TERM "$pid"
  for _ in $(seq 1 20); do
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.5
  done
  if kill -0 "$pid" 2>/dev/null; then
    die "CRM pid $pid did not stop after SIGTERM; inspect it manually"
  fi
  rm -f "$CRM_PID_FILE"
  say "  CRM stopped (pid $pid)"
else
  say "  CRM not running"
fi

# 2. Voice + PBX. `stop` keeps containers and volumes; `down` is deliberately not used.
say "  stopping Voice + PBX"
(
  cd "$VOICE_REPO"
  docker compose \
    --env-file "$AI_ENV" \
    --env-file "$VOICE_ENV" \
    -f compose.voice-linux.yaml \
    --profile pbx stop
)

# 3. Core + AI.
say "  stopping Core + AI"
(
  cd "$AI_REPO"
  docker compose -f compose.integration.yaml stop
)

# 4. Verify only this stack is down; the SIP client and other projects are untouched.
for port in 8000 8001 8080 8771 8772; do
  if ss -ltnH "sport = :$port" 2>/dev/null | grep -q .; then
    die "port $port is still listening; not everything stopped cleanly"
  fi
done
if ss -lunH 'sport = :15060' 2>/dev/null | grep -q .; then
  die "Asterisk port 15060/udp is still listening"
fi

say "Stopped. Volumes kept: skynet-ai-v01_integration-core-data, skynet-voice-linux_voice-models"
say "The Baresip test container (skynet-sip-client), if running, was not touched."
