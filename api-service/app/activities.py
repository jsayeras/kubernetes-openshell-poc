import logging

from temporalio import activity

from .execution.agent_run import run as run_isolated_agent

logger = logging.getLogger(__name__)

APPROVED_AGENTS = {
    "hello-world-a": run_isolated_agent,
    "hello-world-c": run_isolated_agent,
}


@activity.defn
async def run_agent(task: str) -> str:
    normalized = " ".join(task.lower().strip().split())
    if normalized not in {"run the hello-world job", "run hello world"}:
        raise ValueError(f"agent task is not approved: {task!r}")
    logger.info("agent selected profile", extra={"task": normalized, "profile": "hello-world"})
    return (await run_isolated_agent(prompt=task, profile_name="hello-world"))["reply"]


@activity.defn
async def run_agentic(name: str) -> str:
    tool = APPROVED_AGENTS.get(name.lower().strip())
    if tool is None:
        raise ValueError("agent profile is not approved")
    return (await tool(profile_name=name.lower().strip()))["reply"]


@activity.defn
async def run_conversation_turn(
    prompt: str,
    session_id: str | None = None,
    namespace: str | None = None,
    keep_namespace: bool = False,
    profile_name: str = "hello-world-c",
) -> dict[str, str]:
    return await run_isolated_agent(
        prompt=prompt,
        session=session_id,
        namespace=namespace,
        keep_namespace=keep_namespace,
        profile_name=profile_name,
    )
