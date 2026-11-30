from datetime import timedelta

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from .activities import run_agent, run_agentic, run_conversation_turn


@workflow.defn
class HelloWorkflow:
    @workflow.run
    async def run(self, task: str = "run the hello-world job") -> str:
        return await workflow.execute_activity(
            run_agent,
            args=[task],
            start_to_close_timeout=timedelta(seconds=300),
            schedule_to_close_timeout=timedelta(seconds=360),
        )


@workflow.defn
class AgenticWorkflow:
    @workflow.run
    async def run(self, name: str = "hello-world-a") -> str:
        return await workflow.execute_activity(
            run_agentic,
            args=[name],
            start_to_close_timeout=timedelta(seconds=600),
            schedule_to_close_timeout=timedelta(seconds=720),
        )


@workflow.defn
class ConversationWorkflow:
    def __init__(self):
        self.phase = "starting"
        self.session_id: str | None = None
        self.namespace: str | None = None
        self.resume_prompt: str | None = None
        self.last_reply: str | None = None

    @workflow.signal
    async def resume(self, prompt: str) -> None:
        if self.phase != "paused":
            raise ValueError("conversation is not paused")
        self.resume_prompt = prompt

    @workflow.query
    def state(self) -> dict[str, str | None]:
        return {
            "phase": self.phase,
            "session_id": self.session_id,
            "namespace": self.namespace,
            "last_reply": self.last_reply,
        }

    @workflow.run
    async def run(self, initial_prompt: str = "hi", auto_resume: bool = False) -> dict[str, str]:
        self.phase = "running"
        first = await workflow.execute_activity(
            run_conversation_turn,
            args=[
                "The user said hi. Reply with one snarky but harmless greeting. Return only the greeting.",
                None,
                None,
                True,
            ],
            start_to_close_timeout=timedelta(seconds=900),
            schedule_to_close_timeout=timedelta(seconds=1020),
        )
        self.session_id = first["session_id"]
        self.namespace = first.get("namespace")
        self.last_reply = first["reply"]
        self.phase = "paused"
        if auto_resume:
            await workflow.sleep(timedelta(seconds=1))
            self.resume_prompt = "bye"
        else:
            await workflow.wait_condition(lambda: self.resume_prompt is not None)
        prompt = self.resume_prompt
        self.resume_prompt = None
        self.phase = "running"
        final = await workflow.execute_activity(
            run_conversation_turn,
            args=[
                f"The user said {prompt!r}. Reply with a short snarky but harmless goodbye, then finish.",
                self.session_id,
                self.namespace,
                False,
            ],
            start_to_close_timeout=timedelta(seconds=900),
            schedule_to_close_timeout=timedelta(seconds=1020),
        )
        self.last_reply = final["reply"]
        self.phase = "completed"
        return {"hi_reply": first["reply"], "bye_reply": final["reply"]}
