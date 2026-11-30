#!/usr/bin/env bash
set -u -o pipefail

CONTEXT="${KUBE_CONTEXT:-kind-agent-platform2}"
PLATFORM_NS="${PLATFORM_NAMESPACE:-agent-platform2}"
OPEN_NS="${OPEN_SHELL_NAMESPACE:-openshell}"
WORKSPACE_NS="${OPEN_SHELL_WORKSPACE_NAMESPACE:-openshell-openshell-agent-platform2}"
WORKSPACE="${OPENSHELL_WORKSPACE:-agent-platform2}"
API_URL="${API_URL:-http://127.0.0.1:8082}"
WORKFLOW_ID="${1:-}"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT_DIR="${2:-diagnostics/agent-platform2-startc-${STAMP}}"
mkdir -p "$OUT_DIR"
LOG="$OUT_DIR/diagnosis.log"
exec > >(tee -a "$LOG") 2>&1

section() {
  printf '\n\n===== %s =====\n' "$1"
}

run() {
  printf '\n$ %s\n' "$*"
  "$@" || printf '[exit=%s]\n' "$?"
}

run_shell() {
  printf '\n$ %s\n' "$1"
  bash -c "$1" || printf '[exit=%s]\n' "$?"
}

section "diagnosis metadata"
if [ -z "$WORKFLOW_ID" ]; then
  section "start fresh conversation"
  printf '\n$ curl --max-time 15 --silent --show-error -X POST %s/startc\n' "$API_URL"
  START_RESPONSE="$(curl --max-time 15 --silent --show-error -X POST "$API_URL/startc" || true)"
  printf '%s\n' "$START_RESPONSE"
  WORKFLOW_ID="$(printf '%s' "$START_RESPONSE" | sed -n 's/.*"workflow_id":"\([^"]*\)".*/\1/p')"
  if [ -z "$WORKFLOW_ID" ]; then
    echo "Could not extract a workflow_id from /startc; continuing with infrastructure diagnostics."
  else
    echo "New conversation workflow: $WORKFLOW_ID"
  fi
fi
printf 'timestamp=%s\ncontext=%s\nplatform_namespace=%s\nworkspace=%s\napi_url=%s\nworkflow_id=%s\noutput=%s\n' \
  "$(date -Is)" "$CONTEXT" "$PLATFORM_NS" "$WORKSPACE" "$API_URL" "${WORKFLOW_ID:-<not supplied>}" "$OUT_DIR"

section "local tool versions"
run kubectl version --client=true --output=yaml
run helm version --short
run openshell --version
run openshell gateway list

section "cluster and node health"
run kubectl --context "$CONTEXT" get nodes -o wide
run kubectl --context "$CONTEXT" get events -A --sort-by=.lastTimestamp | tail -100
run kubectl --context "$CONTEXT" get pods -A -o wide

section "platform workloads"
run kubectl --context "$CONTEXT" -n "$PLATFORM_NS" get pods,svc,endpoints -o wide
run kubectl --context "$CONTEXT" -n "$PLATFORM_NS" get deploy -o yaml
run kubectl --context "$CONTEXT" -n "$PLATFORM_NS" logs deploy/agent-platform-api --tail=400
run kubectl --context "$CONTEXT" -n "$PLATFORM_NS" logs deploy/agent-platform-worker --tail=400
run kubectl --context "$CONTEXT" -n "$PLATFORM_NS" logs deploy/agent-platform-worker --previous --tail=200

section "workflow status"
if [ -n "$WORKFLOW_ID" ]; then
  run curl --max-time 15 --silent --show-error "$API_URL/workflows/$WORKFLOW_ID"
  run curl --max-time 15 --silent --show-error "$API_URL/start/$WORKFLOW_ID"
else
  echo "No workflow ID supplied; pass it as the first argument."
fi

section "Temporal service health"
run kubectl --context "$CONTEXT" -n temporal get pods,svc,endpoints -o wide
run kubectl --context "$CONTEXT" -n temporal logs deploy/temporal-frontend --tail=250
run kubectl --context "$CONTEXT" -n temporal logs deploy/temporal-history --tail=250
run kubectl --context "$CONTEXT" -n temporal logs deploy/temporal-matching --tail=250

section "OpenShell gateway health"
run kubectl --context "$CONTEXT" -n "$OPEN_NS" get pods,svc,endpoints -o wide
mapfile -t OPENSHELL_PODS < <(kubectl --context "$CONTEXT" -n "$OPEN_NS" get pods \
  -l app.kubernetes.io/instance=openshell -o name 2>/dev/null || true)
if [ "${#OPENSHELL_PODS[@]}" -eq 0 ]; then
  mapfile -t OPENSHELL_PODS < <(kubectl --context "$CONTEXT" -n "$OPEN_NS" get pods \
    -o name 2>/dev/null | grep '/openshell' || true)
fi
if [ "${#OPENSHELL_PODS[@]}" -eq 0 ]; then
  echo "Could not determine an OpenShell pod."
else
  for openshell_pod in "${OPENSHELL_PODS[@]}"; do
    run kubectl --context "$CONTEXT" -n "$OPEN_NS" logs "$openshell_pod" --all-containers --tail=500
  done
fi
run kubectl --context "$CONTEXT" -n "$OPEN_NS" get events --sort-by=.lastTimestamp

section "OpenShell workspace and provider metadata"
run openshell gateway select "${CONTEXT}"
run openshell workspace get "$WORKSPACE"
run openshell provider list --workspace "$WORKSPACE"
run openshell provider list --workspace "$WORKSPACE" --output json
run openshell profile list --workspace "$WORKSPACE"
run openshell profile list --workspace "$WORKSPACE" --type provider --output json

section "sandbox inventory"
run kubectl --context "$CONTEXT" get sandboxes -A --sort-by=.metadata.creationTimestamp
run kubectl --context "$CONTEXT" -n "$WORKSPACE_NS" get pods -o wide --show-labels
run kubectl --context "$CONTEXT" -n "$WORKSPACE_NS" get networkpolicy -o yaml

mapfile -t SANDBOX_PODS < <(kubectl --context "$CONTEXT" -n "$WORKSPACE_NS" get pods \
  -l 'openshell.ai/boundary-role=workload' \
  --sort-by=.metadata.creationTimestamp -o jsonpath='{range .items[*]}{.metadata.name}{"\n"}{end}' 2>/dev/null)

if [ "${#SANDBOX_PODS[@]}" -eq 0 ]; then
  echo "No workload sandbox pods found."
else
  # Capture the newest three to include retries without producing unbounded logs.
  mapfile -t SANDBOX_PODS < <(printf '%s\n' "${SANDBOX_PODS[@]}" | tail -3)
  for sandbox in "${SANDBOX_PODS[@]}"; do
    section "sandbox $sandbox"
    run kubectl --context "$CONTEXT" -n "$WORKSPACE_NS" get pod "$sandbox" -o wide --show-labels
    run kubectl --context "$CONTEXT" -n "$WORKSPACE_NS" describe pod "$sandbox"
    run kubectl --context "$CONTEXT" -n "$WORKSPACE_NS" logs "$sandbox" --all-containers --tail=500
    run kubectl --context "$CONTEXT" -n "$WORKSPACE_NS" exec "$sandbox" -c agent -- sh -c \
      'printf "-- opencode config --\n"; cat /tmp/opencode.json 2>&1; printf "\n-- runtime --\n"; command -v opencode; opencode --version; printf "\n-- credential presence --\n"; env | awk -F= "/^(OPENROUTER_API_KEY|NVIDIA_API_KEY)=/ {print \$1\"=<set>\"}"'
  done
fi

section "sandbox supervisors"
run kubectl --context "$CONTEXT" -n "$WORKSPACE_NS" get pods \
  -l 'openshell.ai/boundary-role=supervisor' -o wide --show-labels
mapfile -t SUPERVISORS < <(kubectl --context "$CONTEXT" -n "$WORKSPACE_NS" get pods \
  -l 'openshell.ai/boundary-role=supervisor' \
  --sort-by=.metadata.creationTimestamp -o jsonpath='{range .items[*]}{.metadata.name}{"\n"}{end}' 2>/dev/null | tail -3)
for supervisor in "${SUPERVISORS[@]}"; do
  section "supervisor $supervisor"
  run kubectl --context "$CONTEXT" -n "$WORKSPACE_NS" logs "$supervisor" --all-containers --tail=500
  run kubectl --context "$CONTEXT" -n "$WORKSPACE_NS" describe pod "$supervisor"
done

section "recent OpenShell custom resources"
run kubectl --context "$CONTEXT" -n "$WORKSPACE_NS" get sandbox -o yaml
run kubectl --context "$CONTEXT" -n "$WORKSPACE_NS" get pvc -o wide

section "credential-safe environment summary"
run_shell 'env | sed -E "s/(TOKEN|KEY|PASSWORD|SECRET|CREDENTIAL)=.*/\1=<set>/I" | sort | grep -E "(NVIDIA|OPENROUTER|OPENSHELL|TEMPORAL|KUBE|PLATFORM)" || true'

section "diagnosis complete"
echo "Full diagnosis saved to: $LOG"
