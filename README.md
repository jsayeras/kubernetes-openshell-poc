# Kubernetes OpenShell PoC

This is the OpenShell execution variant of Agent Platform. It uses NVIDIA OpenShell for agent execution; gVisor and Cilium are not used. Calico is installed because OpenShell requires a CNI that enforces Kubernetes `NetworkPolicy`. The deployment defaults to the separate `agent-platform2` cluster and namespace.

See [the architecture and security documentation](docs/architecture.md) and the [execution-substrate comparison](docs/comparison.md).

## Prerequisites

Install Docker, kind, kubectl, Helm 3, Task, and the OpenShell CLI. Supply
`NVIDIA_NIM_KEY` and/or `OPEN_ROUTER_KEY` in the shell or an external environment
file. The deployment and provider check look for `native.env` first, then
`openshell.env`, under `~/.config/agent-platform/`. The defaults respect
`XDG_CONFIG_HOME`. Set `AGENT_PLATFORM_ENV_FILE` to select a specific file.

GHCR authentication is required for the OpenShell OCI chart. The task uses an authenticated GitHub CLI session automatically when available:

```sh
gh auth login
task deploy
```

Alternatively, set `GITHUB_PAT` to a GitHub personal access token (classic) with
`read:packages` in the shell or the selected external file. The task looks up
the account login using `gh api user`. If `gh` is unavailable, set
`GITHUB_USERNAME` to the GitHub account login.

```sh
export GHCR_USERNAME=your-github-user
export GHCR_TOKEN='<PAT>'
```

## Deploy

```sh
NVIDIA_NIM_KEY=... OPEN_ROUTER_KEY=... task deploy
```

The deployment also accepts `NVIDIA_API_KEY` as the canonical NVIDIA variable and maps `NVIDIA_NIM_KEY` to it.

The bootstrap creates a kind cluster, installs Calico, Temporal, KEDA, local-path storage, the pinned Kubernetes SIG Agent Sandbox controller, and the NVIDIA OpenShell 0.1.8 gateway. OpenShell provisions each agent as a sandbox with a separate workload and supervisor, a managed workspace namespace, a persistent workspace PVC, and policy-mediated egress. The local PoC gateway intentionally uses plaintext plus unauthenticated user calls; do not expose this configuration outside the trusted local cluster.

The deployment registers every provider whose credential is present. To verify both provider endpoints without printing credentials:

```sh
task providers:check
```

For manual gateway setup, the NVIDIA profile is:

```sh
kubectl -n openshell port-forward service/openshell 18080:8080
openshell gateway add http://127.0.0.1:18080 --local --name kind-agent-platform2
openshell gateway select kind-agent-platform2
openshell profile import --workspace agent-platform2 --file kubernetes/openshell-nvidia-nim.yaml
NVIDIA_API_KEY="$NVIDIA_NIM_KEY" openshell provider create --workspace agent-platform2 --name nvidia-nim-opencode --type nvidia-nim-opencode --credential NVIDIA_API_KEY
```

OpenShell policy allows DNS plus HTTPS only to declared provider endpoints: `integrate.api.nvidia.com` for NVIDIA NIM and `openrouter.ai` for OpenRouter. The standalone Kubernetes chart additionally permits TCP/443 egress; OpenShell sandboxes use the stricter provider policy.

The API worker uses the OpenShell Python SDK to create a sandbox in workspace `agent-platform2`, executes `/usr/local/bin/hello-world-a` through the local development gateway, and deletes the sandbox after the workflow. Conversation turns reuse the same OpenShell sandbox and its workspace until completion. Credentials are attached as an OpenShell provider; they are not placed in Kubernetes Secrets, ConfigMaps, Job arguments, or worker logs.

Run the smoke test with:

```sh
task app:smoke
```

The API is exposed locally with:

```sh
kubectl port-forward service/agent-platform-api 8080:8080 -n agent-platform2
curl -X POST http://127.0.0.1:8080/start
```

For the browser UIs:

```sh
task expose
```

Temporal is at <http://localhost:8081> and FastAPI is at <http://localhost:8082/docs>.

For a focused investigation, use `task diagnose:conversation WORKFLOW_ID=conversation-...` and `task diagnose:sandbox SANDBOX=agent-...`. Both commands save credential-safe output under `diagnostics/`.

OpenShell’s Kubernetes deployment is experimental and its chart/SDK APIs are versioned independently of this proof of concept. Keep the chart version, gateway images, Agent Sandbox controller, and Python SDK aligned when upgrading.
