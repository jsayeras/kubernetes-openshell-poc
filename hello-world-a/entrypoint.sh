#!/bin/sh
set -eu

model="${AGENT_MODEL:-openrouter/nvidia/nemotron-3.5-lightning:free}"
provider="${AGENT_PROVIDER:-openrouter}"
prompt="${AGENT_PROMPT:-Say hello in a snarky but harmless way. Return only the final greeting.}"
session="${AGENT_SESSION_ID:-}"

case "$provider" in
  nvidia-nim|nvidia-nim-opencode)
    config_provider=nvidia-nim
    base_url=https://integrate.api.nvidia.com/v1
    api_key_env=NVIDIA_API_KEY
    ;;
  openrouter|openrouter-opencode)
    config_provider=openrouter
    base_url=https://openrouter.ai/api/v1
    api_key_env=OPENROUTER_API_KEY
    ;;
  *)
    config_provider="$provider"
    base_url=""
    api_key_env=""
    ;;
esac
base_url="${AGENT_BASE_URL:-$base_url}"
api_key_env="${AGENT_SECRET_ENV:-$api_key_env}"
if [ -z "$base_url" ] || [ -z "$api_key_env" ]; then
  echo "Missing endpoint or credential configuration for provider: $provider" >&2
  exit 2
fi

model_id="$model"
case "$model" in
  "$config_provider"/*) model_id="${model#"$config_provider/"}" ;;
  *) : ;;
esac
model_ref="${config_provider}/${model_id}"

node -e '
const [provider, model, baseURL, credential] = process.argv.slice(1);
process.stdout.write(JSON.stringify({
  $schema: "https://opencode.ai/config.json",
  model: provider + "/" + model,
  providers: {
    [provider]: {
      name: provider,
      env: [credential],
      package: "@opencode/ai/providers/openai-compatible",
      settings: { baseURL },
      models: { [model]: { name: model, modelID: model } }
    }
  }
}));
' "$config_provider" "$model_id" "$base_url" "$api_key_env" > /tmp/opencode.json
export OPENCODE_CONFIG=/tmp/opencode.json
export OPENCODE_DISABLE_MODELS_FETCH=1
export XDG_DATA_HOME=/tmp/opencode-data
export XDG_STATE_HOME=/tmp/opencode-state
export XDG_CACHE_HOME=/tmp/opencode-cache
mkdir -p "$XDG_DATA_HOME" "$XDG_STATE_HOME" "$XDG_CACHE_HOME"

if [ -n "$session" ]; then
  opencode run --standalone --model "$model_ref" --format json --session "$session" "$prompt"
else
  opencode run --standalone --model "$model_ref" --format json "$prompt"
fi | node -e '
let text = "";
let session = "";
let error = "";
function collectText(value) {
  if (!value || typeof value !== "object") return;
  for (const [key, child] of Object.entries(value)) {
    if ((key === "text" || key === "delta") && typeof child === "string") text += child;
    else if (child && typeof child === "object") collectText(child);
  }
}
process.stdin.on("data", chunk => {
  for (const line of chunk.toString().split("\n")) {
    try {
      const event = JSON.parse(line);
      const data = event.data || event.properties || {};
      if (event.sessionID || data.sessionID || data.sessionId) {
        session = event.sessionID || data.sessionID || data.sessionId;
      }
      if (event.error && event.error.message) error = String(event.error.message);
      if (data.error && data.error.message) error = String(data.error.message);
      collectText(event);
    } catch (_) {}
  }
});
process.stdin.on("end", () => process.stdout.write(JSON.stringify({reply: text.trim(), session_id: session, error})));
'
