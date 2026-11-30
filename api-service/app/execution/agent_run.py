import asyncio
import ast
import json
import logging
import uuid

from openshell import SandboxClient, SandboxError, WorkspaceClient
from openshell._proto import openshell_pb2

from ..agent_profiles import AgentProfile
from ..config import AGENT_PROFILE_CONFIG_MAP, AGENT_PROFILE_NAMESPACE
from .output import sanitize, short_error

logger = logging.getLogger(__name__)
OPENSHELL_ENDPOINT = "openshell.openshell.svc.cluster.local:8080"
OPENSHELL_WORKSPACE = "agent-platform2"


def _profile(profile_name: str) -> AgentProfile:
    from kubernetes import client, config
    import yaml
    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()
    registry = client.CoreV1Api().read_namespaced_config_map(
        AGENT_PROFILE_CONFIG_MAP, AGENT_PROFILE_NAMESPACE
    )
    profiles = yaml.safe_load((registry.data or {}).get("profiles.yaml", "{}")) or {}
    providers = yaml.safe_load((registry.data or {}).get("ai-providers.yaml", "{}")) or {}
    data = profiles.get(profile_name)
    if not isinstance(data, dict):
        raise RuntimeError(f"agent profile is not registered: {profile_name}")
    data["name"] = profile_name
    return AgentProfile.from_registry(data, providers)


def _ensure_workspace(shell: SandboxClient) -> None:
    workspaces = WorkspaceClient.from_sandbox_client(shell)
    try:
        workspaces.get(OPENSHELL_WORKSPACE)
    except Exception:
        try:
            workspaces.create(OPENSHELL_WORKSPACE)
        except Exception as exc:
            try:
                workspaces.get(OPENSHELL_WORKSPACE)
            except Exception:
                raise RuntimeError(f"failed to create OpenShell workspace: {short_error(exc)}") from None


def _sandbox_spec(profile: AgentProfile, prompt: str, session: str | None) -> openshell_pb2.SandboxSpec:
    spec = openshell_pb2.SandboxSpec(
        template=openshell_pb2.SandboxTemplate(image=profile.image),
        command=["sleep", "infinity"] if profile.name != "hello-world" else ["sleep", "infinity"],
    )
    spec.environment["AGENT_PROMPT"] = prompt
    spec.environment["AGENT_SESSION_ID"] = session or ""
    spec.environment["AGENT_MODEL"] = profile.model
    if profile.provider:
        spec.providers.append(profile.provider.name)
        spec.environment["AGENT_PROVIDER"] = profile.provider.name
    return spec


async def run(prompt: str | None = None, session: str | None = None,
              namespace: str | None = None, keep_namespace: bool = False,
              profile_name: str = "hello-world-a") -> dict[str, str]:
    if profile_name not in {"hello-world", "hello-world-a", "hello-world-c"}:
        raise ValueError(f"agent profile is not approved: {profile_name}")
    profile = _profile(profile_name)
    sandbox_name = namespace or f"agent-{uuid.uuid4().hex[:12]}"
    shell = SandboxClient(OPENSHELL_ENDPOINT, timeout=90)
    success = False
    try:
        logger.info("OpenShell preparing workspace", extra={"workspace": OPENSHELL_WORKSPACE, "profile": profile.name})
        _ensure_workspace(shell)
        if namespace:
            logger.info("OpenShell reusing sandbox", extra={"sandbox": sandbox_name})
            session_client = shell.get_session(sandbox_name, workspace=OPENSHELL_WORKSPACE)
        else:
            logger.info("OpenShell creating sandbox", extra={"sandbox": sandbox_name, "image": profile.image})
            shell.create(workspace=OPENSHELL_WORKSPACE,
                         spec=_sandbox_spec(profile, prompt or "", session),
                         name=sandbox_name,
                         labels={"agent-platform.io/profile": profile.name})
            shell.wait_ready(sandbox_name, workspace=OPENSHELL_WORKSPACE, timeout_seconds=300)
            logger.info("OpenShell sandbox ready", extra={"sandbox": sandbox_name})
            session_client = shell.get_session(sandbox_name, workspace=OPENSHELL_WORKSPACE)
        if profile.name == "hello-world":
            message = str(profile.config.get("message", "hello world"))
            hello_payload = json.dumps({"reply": message, "session_id": ""})
            command = ["python", "-c", f"import json; print(json.dumps({hello_payload}))"]
        else:
            command = ["/usr/local/bin/hello-world-a"]
        agent_env = {
            "AGENT_PROMPT": prompt or "",
            "AGENT_SESSION_ID": session or "",
            "AGENT_MODEL": profile.model,
        }
        if profile.provider:
            agent_env.update(
                AGENT_PROVIDER=profile.provider.name,
                AGENT_BASE_URL=profile.provider.base_url,
                AGENT_SECRET_ENV=profile.provider.secret_env,
            )
        result = await asyncio.to_thread(
            session_client.exec,
            command,
            env=agent_env,
            timeout_seconds=300, no_login_shell=True,
        )
        logger.info("OpenShell agent exec returned", extra={"sandbox": sandbox_name, "exit_code": result.exit_code})
        if result.exit_code != 0:
            raise RuntimeError(f"OpenShell agent exited {result.exit_code}: {short_error(result.stderr)}")
        raw = result.stdout.strip()
        try:
            payload = json.loads(raw)
        except (TypeError, ValueError) as exc:
            try:
                payload = ast.literal_eval(raw)
            except (SyntaxError, ValueError) as fallback_exc:
                raise RuntimeError(f"agent returned invalid result JSON: {short_error(exc)}; raw={raw[:1000]!r}; fallback={short_error(fallback_exc)}") from None
        if not isinstance(payload, dict) or not isinstance(payload.get("reply"), str):
            raise RuntimeError("agent result must contain a string reply")
        if payload.get("error"):
            raise RuntimeError(f"agent provider error: {short_error(payload['error'], 1000)}")
        if not payload["reply"].strip():
            raise RuntimeError("agent returned an empty reply")
        result = {"reply": sanitize(payload["reply"]),
                  "session_id": str(payload.get("session_id") or session or ""),
                  "namespace": sandbox_name}
        success = True
        return result
    except SandboxError as exc:
        raise RuntimeError(f"OpenShell sandbox failed: {short_error(exc)}") from None
    finally:
        # A retained sandbox is only valid after a successful first turn. If
        # OpenCode, provider access, or the OpenShell exec fails, deleting it
        # here prevents Temporal activity retries from accumulating agents.
        if not keep_namespace or not success:
            try:
                shell.delete(sandbox_name, workspace=OPENSHELL_WORKSPACE, allow_missing=True)
            except Exception:
                logger.exception("failed to delete OpenShell sandbox", extra={"sandbox": sandbox_name})
        shell.close()
