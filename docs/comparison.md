# Kubernetes agent execution comparison

This document compares the four platform variants using the same terminology and security questions. All four share the FastAPI → Temporal → worker shape and are local `kind` deployments intended for trusted operators. They differ in where agent execution, persistence, credential mediation, and isolation are implemented.

## Naming

| Project name | Project directory | Execution substrate | Primary distinction |
| --- | --- | --- | --- |
| Kubernetes Native PoC | `kubernetes-native-poc` | Kubernetes Job + gVisor `runsc` | Direct Kubernetes orchestration with per-run namespaces |
| Kubernetes OpenShell PoC | `kubernetes-openshell-poc` | NVIDIA OpenShell sandbox | OpenShell gateway/provider/policy controls |
| Kubernetes Substrate PoC | `kubernetes-substrate-poc` | Agent Substrate gVisor actor | Actor lifecycle, router, worker pool, and snapshots |
| Kubernetes OpenSandbox PoC | `kubernetes-opensandbox-poc` | OpenSandbox BatchSandbox | Sandbox lifecycle controller and filesystem snapshot resume |

## At-a-glance comparison

| Concern | Native | OpenShell | Substrate | OpenSandbox |
| --- | --- | --- | --- | --- |
| Workload unit | Kubernetes Job | OpenShell sandbox | Substrate actor | BatchSandbox |
| Pause/resume | Reuses a namespace/PVC and OpenCode session | Reuses the OpenShell sandbox/workspace | Suspends/restores actor memory and filesystem snapshot | Commits/restores filesystem snapshot; pod is recreated |
| Isolation boundary | gVisor plus restricted pod settings | OpenShell-managed workload/supervisor; standard kind runtime in this PoC | gVisor actor inside Substrate worker pool | OpenSandbox pod; standard kind runtime in this PoC |
| Network control | Cilium per-namespace egress policy | OpenShell policy-mediated provider egress; Calico for Kubernetes policies | Substrate actor egress router and policy | OpenSandbox egress sidecar and credential vault |
| Provider credential path | Vault Agent file injection in the Job | OpenShell provider attachment | Substrate egress gateway resolves a Kubernetes Secret | Worker writes credential into the gateway/sidecar vault |
| Stored conversation state | Per-run local-path PVC | OpenShell workspace | Substrate snapshot storage plus Temporal history | OCI snapshot registry plus Temporal history |
| Strongest control | Simple, visible Kubernetes policy boundary | Provider and sandbox policy abstraction | Actor lifecycle and snapshot/mTLS controls | Snapshot-backed sandbox lifecycle and gateway credential mediation |
| Main residual risk | Powerful worker ClusterRole and unauthenticated API | Trusted local gateway and experimental OpenShell APIs | Broad control-plane/credential-provider privileges | Standard node runtime, privileged support components, and local registry |

## Common architecture sections

Each project’s `docs/architecture.md` uses the same section order:

1. Purpose and scope
2. Components and trust boundaries
3. Workflow lifecycle
4. Credential and network flows
5. Hardening in place
6. Limitations
7. Further hardening
8. Verification

The comparison intentionally separates controls that belong to the shared platform from controls supplied by the execution substrate. A stronger sandbox does not automatically secure the API, Temporal, credentials, images, persistence, or operator access.

## Security conclusions

### Native

Native has the smallest moving surface and the clearest Kubernetes audit trail. It is the easiest variant to reason about, but the worker’s cluster-wide provisioning permissions are substantial. Before shared use, add caller authentication, Temporal TLS/authorization, production secret management, immutable image policy, and a controller to reduce worker RBAC.

### OpenShell

OpenShell centralizes sandbox and provider handling, and avoids putting provider credentials in Jobs or worker logs. The local deployment still trusts an unauthenticated development gateway, depends on experimental/version-sensitive APIs, and should not be exposed outside a trusted host without gateway TLS/authentication, stronger namespace policy, and credential-store hardening.

### Substrate

Substrate provides the strongest explicit actor control-plane model in this set: scoped atespace authorization, mTLS router traffic, gVisor actors, and memory-fidelity snapshots. The control plane and credential provider become high-value components, and snapshot/Temporal history can retain sensitive prompts, replies, and session state. Shared use requires strict identity, storage retention, provider-secret scoping, and dedicated worker nodes.

### OpenSandbox

OpenSandbox provides a clear lifecycle API, gateway, egress sidecar, and snapshot-based resume. It also introduces privileged or host-sensitive components such as the sidecar and snapshot committer. The local registry, gateway, internal vault hop, standard kind runtime, and snapshot contents need production-grade authentication, TLS, image provenance, node separation, and retention controls.

## Recommended decision rule

- Choose **Native** when direct Kubernetes visibility and a small control surface matter most.
- Choose **OpenShell** when provider registration and sandbox policy should be delegated to OpenShell.
- Choose **Substrate** when actor lifecycle, memory snapshots, and explicit control-plane authorization are primary requirements.
- Choose **OpenSandbox** when BatchSandbox lifecycle and filesystem snapshot resume are the desired integration model.

Regardless of substrate, treat caller identity, Temporal authorization, provider spend limits, image provenance, sensitive workflow history, and operator access as platform-level responsibilities.
