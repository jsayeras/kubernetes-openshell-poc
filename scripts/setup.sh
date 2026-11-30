#!/usr/bin/env bash
set -Eeuo pipefail

CLUSTER_NAME="${KIND_CLUSTER_NAME:-agent-platform2}"
KUBE_CONTEXT="kind-${CLUSTER_NAME}"

require_command() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "error: required command not found: $1" >&2
    exit 1
  fi
}

for command in docker kind kubectl helm task; do
  require_command "$command"
done

docker info >/dev/null

cluster_exists=false
if kind get clusters 2>/dev/null | grep -Fxq "$CLUSTER_NAME"; then
  cluster_exists=true
fi

if [[ "$cluster_exists" == true ]]; then
  if kubectl --context "$KUBE_CONTEXT" get nodes >/dev/null 2>&1; then
    echo "Using healthy kind cluster: $CLUSTER_NAME"
  else
    echo "The kind cluster exists but its Kubernetes context is unusable; recreating it."
    kind delete cluster --name "$CLUSTER_NAME"
    kind create cluster --name "$CLUSTER_NAME" --config kubernetes/kind-calico.yaml
  fi
else
  kind create cluster --name "$CLUSTER_NAME" --config kubernetes/kind-calico.yaml
fi

kind export kubeconfig --name "$CLUSTER_NAME"
kubectl config use-context "$KUBE_CONTEXT"
kubectl get nodes

task app:deploy KIND_CLUSTER_NAME="$CLUSTER_NAME" KUBE_CONTEXT="$KUBE_CONTEXT"
task app:smoke KIND_CLUSTER_NAME="$CLUSTER_NAME" KUBE_CONTEXT="$KUBE_CONTEXT"
