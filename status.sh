#!/usr/bin/env bash
# SkyNet Signal — report the state of the integrated demo.
# Exit code 0 only when every required component is running, healthy and answering.
set -euo pipefail

HOME_DIR="${HOME:-/home/kate}"
AI_REPO="${SKYNET_AI_REPO:-$HOME_DIR/skynet-ai-v01}"
VOICE_REPO="${SKYNET_VOICE_REPO:-$HOME_DIR/skynet-voice}"
CRM_REPO="${SKYNET_CRM_REPO:-$HOME_DIR/skynet-crm-integration}"
CORE_PORT="${CORE_PORT:-8000}"
AI_PORT="${AI_PORT:-8001}"
CRM_PORT="${CRM_PORT:-8080}"
STATE_DIR="${SKYNET_STATE_DIR:-${XDG_STATE_HOME:-$HOME_DIR/.local/state}/skynet-signal}"
CRM_PID_FILE="$STATE_DIR/crm.pid"

QUIET=0
[ "${1:-}" = "--quiet" ] && QUIET=1

FAILS=0
WARNS=0
fail() { FAILS=$((FAILS + 1)); printf 'FAIL  %s\n' "$*" >&2; }
warn() { WARNS=$((WARNS + 1)); printf 'WARN  %s\n' "$*" >&2; }
ok() { [ "$QUIET" -eq 1 ] || printf 'OK    %s\n' "$*"; }

container_state() {
  docker inspect --format '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{else}}no-health{{end}}' "$1" 2>/dev/null || true
}

check_container() {
  local name="$1" state
  state="$(container_state "$name")"
  if [ -z "$state" ]; then
    fail "container $name missing"
    return
  fi
  case "$state" in
    "running healthy") ok "container $name running/healthy" ;;
    "running no-health") ok "container $name running (no healthcheck)" ;;
    *) fail "container $name state: $state" ;;
  esac
}

http_ok() {
  local name="$1" url="$2"
  if curl -fsS -m 4 "$url" >/dev/null 2>&1; then
    ok "$name answers $url"
    return 0
  fi
  fail "$name does not answer $url"
  return 1
}

tcp_ok() {
  local name="$1" port="$2"
  if python - "$port" <<'PY' >/dev/null 2>&1
import socket, sys
s = socket.create_connection(("127.0.0.1", int(sys.argv[1])), 2)
s.close()
PY
  then
    ok "$name listens on 127.0.0.1:$port/tcp"
    return 0
  fi
  fail "$name is not listening on 127.0.0.1:$port/tcp"
  return 1
}

[ "$QUIET" -eq 1 ] || printf 'SkyNet Signal status — %s\n' "$(date -Is)"

check_container skynet-ai-v01-core-1
check_container skynet-ai-v01-ai-1
check_container skynet-voice-linux-voice-1
check_container skynet-voice-linux-pbx-1

http_ok "AI" "http://127.0.0.1:$AI_PORT/health" || true
http_ok "Core" "http://127.0.0.1:$CORE_PORT/health/ready" || true
http_ok "CRM API" "http://127.0.0.1:$CRM_PORT/v1/crm/stats" || true
http_ok "CRM manager page" "http://127.0.0.1:$CRM_PORT/manager.html" || true

tcp_ok "Voice AudioSocket" 8771 || true
tcp_ok "Voice HTTP" 8772 || true
if ss -lunH 'sport = :15060' 2>/dev/null | grep -q .; then
  ok "Asterisk SIP listens on 127.0.0.1:15060/udp"
else
  fail "Asterisk SIP is not listening on 127.0.0.1:15060/udp"
fi

# CRM is a host process, not a container. Trust the pid only when cwd/cmdline match.
crm_pid=""
if [ -f "$CRM_PID_FILE" ]; then
  candidate="$(cat "$CRM_PID_FILE" 2>/dev/null || true)"
  if [ -n "$candidate" ] && kill -0 "$candidate" 2>/dev/null; then
    cwd="$(readlink "/proc/$candidate/cwd" 2>/dev/null || true)"
    cmd="$(tr '\0' ' ' < "/proc/$candidate/cmdline" 2>/dev/null || true)"
    if [ "$cwd" = "$CRM_REPO" ] && [[ "$cmd" == *serve_crm.py* ]]; then
      crm_pid="$candidate"
    else
      fail "CRM pid $candidate is unrelated (cwd ${cwd:-unknown}); refusing to trust it"
    fi
  else
    fail "CRM pid file is stale: $CRM_PID_FILE"
  fi
else
  warn "CRM pid file missing: $CRM_PID_FILE (server may have been started manually)"
fi
if [ -n "$crm_pid" ]; then
  ok "CRM server pid $crm_pid in $CRM_REPO"
fi

# Real data counts (never demo fixtures).
stats="$(curl -fsS -m 4 "http://127.0.0.1:$CRM_PORT/v1/crm/stats" 2>/dev/null || true)"
if [ -n "$stats" ]; then
  if [ "$QUIET" -eq 0 ]; then
    printf '%s\n' "$stats" | python -c '
import json, sys
s = json.load(sys.stdin)
print("DATA  cards=%s successful=%s unsuccessful=%s statuses=%s departments=%s" % (
    s.get("total"), s.get("successful"), s.get("unsuccessful"),
    s.get("by_status"), s.get("by_department")))
' || warn "could not parse CRM stats"
  fi
else
  warn "CRM stats unavailable; data counts not checked"
fi

# Voice mode is a behaviour switch, not a secret.
mode="$(docker exec skynet-voice-linux-voice-1 printenv SKYNET_VOICE_HALF_DUPLEX 2>/dev/null || true)"
if [ "$mode" = "1" ]; then
  ok "Voice mode: half-duplex (stable demo profile)"
elif [ "$mode" = "0" ]; then
  warn "Voice mode: full-duplex (barge-in still unproven on live calls)"
else
  warn "Voice mode: unknown (SKYNET_VOICE_HALF_DUPLEX='${mode}')"
fi

for vol in skynet-ai-v01_integration-core-data skynet-voice-linux_voice-models; do
  if docker volume inspect "$vol" >/dev/null 2>&1; then
    ok "volume $vol present (data/models preserved)"
  else
    fail "volume $vol missing"
  fi
done

if [ "$FAILS" -gt 0 ]; then
  [ "$QUIET" -eq 1 ] || printf 'RESULT: %s failure(s), %s warning(s)\n' "$FAILS" "$WARNS"
  exit 1
fi
[ "$QUIET" -eq 1 ] || printf 'RESULT: all checks passed, %s warning(s)\n' "$WARNS"
exit 0
