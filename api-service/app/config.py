import os


def env(name: str, default: str) -> str:
    return os.getenv(name, default)


TEMPORAL_ADDRESS = env("TEMPORAL_ADDRESS", "temporal-frontend.temporal.svc.cluster.local:7233")
TEMPORAL_NAMESPACE = env("TEMPORAL_NAMESPACE", "default")
TEMPORAL_TASK_QUEUE = env("TEMPORAL_TASK_QUEUE", "agent-platform2")
WORKFLOW_TIMEOUT_SECONDS = float(env("WORKFLOW_TIMEOUT_SECONDS", "60"))
KUBERNETES_NAMESPACE = env("KUBERNETES_NAMESPACE", "hello-world")
HELLO_CONFIG_MAP = env("HELLO_CONFIG_MAP", "hello-world-job-config")
AGENTIC_NAMESPACE = env("AGENTIC_NAMESPACE", "hello-world-a")
AGENTIC_CONFIG_MAP = env("AGENTIC_CONFIG_MAP", "hello-world-a-job-config")
AGENT_PROFILE_CONFIG_MAP = env("AGENT_PROFILE_CONFIG_MAP", "agent-profiles")
AGENT_PROFILE_NAMESPACE = env("AGENT_PROFILE_NAMESPACE", "agent-platform2")
OPENROUTER_SECRET = env("OPENROUTER_SECRET", "openrouter-key")
AGENT_PROFILE_NAMESPACE_LABEL = "agent-platform.io/profile"
