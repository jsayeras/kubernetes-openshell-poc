#!/usr/bin/env bash
set -u -o pipefail

agent_env_dir="${XDG_CONFIG_HOME:-$HOME/.config}/agent-platform"
agent_env="${AGENT_PLATFORM_ENV_FILE:-$agent_env_dir/native.env}"
if [ -z "${AGENT_PLATFORM_ENV_FILE:-}" ] && [ ! -f "$agent_env" ]; then
  agent_env="$agent_env_dir/openshell.env"
fi
if [ -f "$agent_env" ]; then
  set -a
  # shellcheck disable=SC1091
  . "$agent_env"
  set +a
fi

STAMP="$(date +%Y%m%d-%H%M%S)"
OUT_DIR="${1:-diagnostics/providers-${STAMP}}"
mkdir -p "$OUT_DIR"
LOG="$OUT_DIR/check.log"
exec > >(tee -a "$LOG") 2>&1

check_models() {
  local name="$1" url="$2" key="$3" body status
  body="$OUT_DIR/${name}-models.json"
  if [ -z "$key" ]; then
    echo "$name: skipped (credential not set)"
    return 0
  fi
  status="$(curl -sS --connect-timeout 10 --max-time 30 -o "$body" -w '%{http_code}' \
    -H "Authorization: Bearer $key" "$url" || true)"
  echo "$name: models_http_status=$status response=$body"
  if [ "$status" != 200 ]; then
    return 1
  fi
}

echo "Provider diagnostics: $(date -Is)"
failures=0
check_models nvidia "https://integrate.api.nvidia.com/v1/models" "${NVIDIA_API_KEY:-${NVIDIA_NIM_KEY:-}}" || failures=$((failures + 1))
check_models openrouter "https://openrouter.ai/api/v1/models" "${OPEN_ROUTER_KEY:-}" || failures=$((failures + 1))
echo "Logs and response bodies saved under $OUT_DIR"
exit "$failures"
