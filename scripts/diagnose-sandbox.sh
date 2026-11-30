#!/usr/bin/env bash
set -u -o pipefail

SANDBOX="${1:-}"
STAMP="$(date +%Y%m%d-%H%M%S)"
if [ -z "$SANDBOX" ]; then
  SANDBOX="diag-nim-$(date +%m%d%H%M%S)"
fi
OUT_DIR="${2:-diagnostics/sandbox-${SANDBOX}-${STAMP}}"
mkdir -p "$OUT_DIR"
LOG="$OUT_DIR/diagnosis.log"
exec > >(tee -a "$LOG") 2>&1

kubectl --context kind-agent-platform2 -n openshell port-forward --address 127.0.0.1 \
  service/openshell :8080 >"$OUT_DIR/port-forward.log" 2>&1 &
gateway_forward=$!
trap 'kill "$gateway_forward" 2>/dev/null || true' EXIT
gateway_port=""
for attempt in $(seq 1 30); do
  gateway_port="$(sed -n 's/^Forwarding from 127\.0\.0\.1:\([0-9]*\) -> .*/\1/p' "$OUT_DIR/port-forward.log")"
  [ -z "$gateway_port" ] || break
  kill -0 "$gateway_forward" 2>/dev/null || break
  sleep 1
done
if [ -z "$gateway_port" ]; then
  cat "$OUT_DIR/port-forward.log" >&2
  exit 1
fi
export OPENSHELL_GATEWAY_ENDPOINT="http://127.0.0.1:$gateway_port"

run() {
  printf '\n$ %s\n' "$*"
  "$@" || printf '[exit=%s]\n' "$?"
}

echo "Sandbox diagnosis: $(date -Is)"
echo "sandbox=$SANDBOX"
if ! openshell sandbox get --workspace agent-platform2 "$SANDBOX" >/dev/null 2>&1; then
  echo "Sandbox does not exist; creating a retained NVIDIA diagnostic sandbox."
  run openshell sandbox create \
    --workspace agent-platform2 \
    --name "$SANDBOX" \
    --from agent-platform/hello-world-a:dev \
    --provider nvidia-nim-opencode
fi

ready=false
for attempt in $(seq 1 60); do
  sandbox_state="$(openshell sandbox get --workspace agent-platform2 "$SANDBOX" 2>&1 || true)"
  printf '%s\n' "$sandbox_state" > "$OUT_DIR/sandbox-state-${attempt}.txt"
  if printf '%s\n' "$sandbox_state" | grep -q 'Phase: Ready'; then
    ready=true
    break
  fi
  if printf '%s\n' "$sandbox_state" | grep -qE 'Phase: (Failed|Error|Terminated)'; then
    printf '%s\n' "$sandbox_state"
    echo "Sandbox failed to become ready." >&2
    exit 1
  fi
  sleep 2
done
if [ "$ready" != true ]; then
  echo "Sandbox did not become Ready within 120 seconds." >&2
  exit 1
fi

run openshell sandbox get --workspace agent-platform2 --output yaml "$SANDBOX"

printf '\n===== runtime check =====\n'
printf 'Local entrypoint: '
sha256sum hello-world-a/entrypoint.sh
run openshell sandbox exec --workspace agent-platform2 --no-tty --no-login-shell --timeout 30 "$SANDBOX" -- \
  sh -c 'command -v opencode; sha256sum /usr/local/bin/hello-world-a; XDG_DATA_HOME=/tmp/opencode-data XDG_STATE_HOME=/tmp/opencode-state XDG_CACHE_HOME=/tmp/opencode-cache opencode --version; test -n "$NVIDIA_API_KEY" && echo NVIDIA_API_KEY_PRESENT || echo NVIDIA_API_KEY_MISSING; getent hosts integrate.api.nvidia.com || true'

printf '\n===== direct NVIDIA HTTPS check =====\n'
run openshell sandbox exec --workspace agent-platform2 --no-tty --no-login-shell --timeout 30 "$SANDBOX" -- \
  sh -c '/usr/local/bin/node -e '\''fetch("https://integrate.api.nvidia.com/v1/models", {headers:{Authorization:`Bearer ${process.env.NVIDIA_API_KEY || ""}`}}).then(async r => { console.log(`HTTP ${r.status}`); console.log((await r.text()).slice(0,1000)); }).catch(e => { console.error(e); process.exit(1); })'\'''

printf '\n===== direct NVIDIA chat check =====\n'
run openshell sandbox exec --workspace agent-platform2 --no-tty --no-login-shell --timeout 60 "$SANDBOX" -- \
  sh -c '/usr/local/bin/node -e '\''fetch("https://integrate.api.nvidia.com/v1/chat/completions", {method:"POST", headers:{Authorization:`Bearer ${process.env.NVIDIA_API_KEY || ""}`, "Content-Type":"application/json"}, body:JSON.stringify({model:"nvidia/nemotron-3.5-bolt-e4b", messages:[{role:"user",content:"Reply with exactly: OK"}], max_tokens:16})}).then(async r => { console.log(`HTTP ${r.status}`); console.log((await r.text()).slice(0,1000)); }).catch(e => { console.error(e); process.exit(1); })'\'''

printf '\n===== OpenCode/NVIDIA check =====\n'
status=0
agent_result="$(openshell sandbox exec --workspace agent-platform2 --no-tty --no-login-shell --timeout 120 \
  --env AGENT_PROVIDER=nvidia-nim-opencode \
  --env AGENT_MODEL=nvidia/nemotron-3.5-bolt-e4b \
  --env 'AGENT_PROMPT=Reply with exactly: OK' \
  "$SANDBOX" -- /usr/local/bin/hello-world-a)" || status=$?
printf '%s\n' "$agent_result"
if [ "$status" -eq 0 ] && ! jq -e '.reply == "OK" and (.error // "") == ""' <<<"$agent_result" >/dev/null; then
  status=1
fi

printf '\nDiagnosis saved to: %s\n' "$LOG"
echo "Sandbox retained for follow-up: $SANDBOX"
echo "Delete it when finished: openshell sandbox delete --workspace agent-platform2 $SANDBOX"
exit "$status"
