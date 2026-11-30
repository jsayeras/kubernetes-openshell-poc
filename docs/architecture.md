# Kubernetes OpenShell PoC architecture and hardening

Kubernetes OpenShell PoC runs the shared FastAPI → Temporal → worker platform with NVIDIA OpenShell as the agent execution substrate. This local `kind` deployment assumes a trusted operator and uses Calico because OpenShell requires an enforcing CNI. See the [execution-substrate comparison](comparison.md) for the relationship to Native, Substrate, and OpenSandbox.

## Purpose and scope

OpenShell owns the agent sandbox, workspace, provider registration, and policy-mediated provider egress. The platform worker creates and deletes OpenShell sandboxes through the local development gateway; Temporal remains responsible for workflow history, timeouts, pause/resume state, and cleanup orchestration.

## Components and trust boundaries

```mermaid
flowchart LR
    User[Local operator] --> API[FastAPI]
    API --> Temporal[Temporal]
    Temporal --> Worker[Temporal worker]
    Worker --> Gateway[OpenShell gateway]
    Gateway --> Sandbox[OpenShell sandbox\nworkload + supervisor]
    Sandbox --> Provider[Approved AI provider]
    Gateway --> Policy[OpenShell provider and egress policy]
    Temporal --> DB[(PostgreSQL)]
    KEDA[KEDA] --> Worker
```

FastAPI and the worker run in the `agent-platform2` application namespace. OpenShell manages its own control and workspace namespaces. A sandbox has a managed workspace and persistent workspace PVC; conversation turns reuse the same sandbox until completion.

## Workflow lifecycle

```mermaid
sequenceDiagram
    participant C as Client
    participant A as FastAPI
    participant T as Temporal
    participant W as Worker
    participant G as OpenShell gateway
    participant S as Sandbox
    participant P as Provider

    C->>A: POST /starta or /startc
    A->>T: Start allowlisted workflow
    T-->>A: Workflow ID
    A-->>C: HTTP 202
    T->>W: Dispatch activity
    W->>G: Create sandbox and select provider
    G->>S: Provision workload and workspace
    W->>G: Execute agent entrypoint
    S->>P: Policy-mediated HTTPS request
    P-->>S: Model response
    S-->>W: Reply and session ID
    W->>G: Delete sandbox after final turn
    W-->>T: Activity result
    T-->>A: Status/result
```

The first conversation turn leaves the sandbox and workspace available for resume. The second turn reuses the same sandbox and OpenCode session, then the workflow deletes the sandbox.

## Credential and network flows

Credentials are registered as OpenShell providers and are not placed in Kubernetes Secrets, ConfigMaps, Job arguments, or worker logs by the application path. OpenShell policy allows DNS and HTTPS only to the provider endpoint declared for the selected profile. The local development gateway currently uses plaintext and unauthenticated user calls; that is a local-trust limitation, not a production control.

## Hardening in place

- OpenShell mediates sandbox creation, provider attachment, and provider egress.
- Provider allowlists restrict traffic to `integrate.api.nvidia.com` and/or `openrouter.ai`.
- FastAPI and worker pods run non-root with dropped capabilities, disabled privilege escalation, read-only filesystems, `RuntimeDefault` seccomp, resource limits, and disabled service-account token automount where configured.
- Calico is installed because the default kind CNI does not enforce Kubernetes NetworkPolicy.
- The worker uses the OpenShell SDK and allowlisted profile names rather than accepting arbitrary sandbox or provider parameters from clients.
- Workflows use explicit activity limits and cleanup activities; diagnostics are written to credential-safe local files.

## Limitations

- The development gateway is plaintext and intentionally permits unauthenticated local calls.
- FastAPI endpoints are intended for trusted local callers and do not provide tenant identity, authorization, or rate limits.
- OpenShell chart and SDK APIs are experimental and must remain version-aligned.
- Kubernetes policy controls and OpenShell policy controls are separate enforcement planes and must both be tested.
- Provider registration and local development configuration can still expose high-value credentials to the gateway or worker host.

## Further hardening

1. Require authenticated TLS for FastAPI, Temporal, and the OpenShell gateway; authorize workflow ownership and sandbox operations per caller.
2. Move provider credentials to an external secret manager or hardened OpenShell credential backend, rotate them, encrypt them at rest, and scope them per provider/tenant.
3. Add default-deny application ingress and egress, allow only Temporal, OpenShell control, DNS, provider, and required registry paths, and test effective policy on Calico.
4. Pin and sign application, base, OpenShell, and controller images; enforce image provenance at admission and scan dependencies in CI.
5. Replace broad development identities with scoped OpenShell workspace roles, restrict control-plane namespace access, and separate sandbox nodes from trusted services.
6. Encrypt and bound retention for Temporal history, OpenShell workspaces, diagnostics, and provider-related audit records. Add orphan-sandbox reconciliation after workflow termination.

## Verification

Run `task app:smoke` after deployment and `task providers:check` for provider connectivity without printing credentials. Verify denied traffic as well as allowed traffic, gateway authentication, sandbox deletion after success/failure/cancellation, and that workflow history and diagnostics do not contain provider keys.
