import logging
import uuid

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from temporalio.client import Client

from .config import TEMPORAL_ADDRESS, TEMPORAL_NAMESPACE, TEMPORAL_TASK_QUEUE
from .execution.output import short_error
from .workflow import AgenticWorkflow, ConversationWorkflow, HelloWorkflow


class AgentRequest(BaseModel):
    name: str


def _failure_detail(failure: Exception) -> str:
    parts: list[str] = []
    current: BaseException | None = failure
    while current is not None and len(parts) < 8:
        detail = short_error(current, 1000)
        if not parts or detail != parts[-1]:
            parts.append(detail)
        cause = getattr(current, "cause", None)
        if not isinstance(cause, BaseException):
            cause = current.__cause__
        current = cause
    return " -> ".join(parts)[:4000]


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
app = FastAPI(title="Agent Platform API")


async def _start_workflow(workflow_type, *args: object, workflow_id: str) -> dict[str, str]:
    temporal = await Client.connect(TEMPORAL_ADDRESS, namespace=TEMPORAL_NAMESPACE)
    handle = await temporal.start_workflow(
        workflow_type,
        args=list(args),
        id=workflow_id,
        task_queue=TEMPORAL_TASK_QUEUE,
    )
    return {
        "status": "accepted",
        "workflow_id": handle.id,
        "run_id": handle.result_run_id,
        "status_url": f"/workflows/{handle.id}",
    }


@app.post("/start", status_code=202)
async def start() -> dict[str, str]:
    try:
        return await _start_workflow(
            HelloWorkflow.run,
            "run the hello-world job",
            workflow_id=f"hello-{uuid.uuid4().hex}",
        )
    except Exception as exc:
        logging.getLogger(__name__).exception("agent workflow submission failed")
        raise HTTPException(status_code=503, detail={"status": "ko", "error": str(exc)}) from exc


@app.post("/starta", status_code=202)
async def starta(request: AgentRequest) -> dict[str, str]:
    if request.name.lower().strip() not in {"hello-world-a", "hello-world-c"}:
        raise HTTPException(status_code=400, detail={"status": "ko", "error": "unknown agent profile"})
    try:
        return await _start_workflow(
            AgenticWorkflow.run,
            request.name.lower().strip(),
            workflow_id=f"hello-a-{uuid.uuid4().hex}",
        )
    except Exception as exc:
        logging.getLogger(__name__).exception("agentic workflow submission failed")
        raise HTTPException(status_code=503, detail={"status": "ko", "error": str(exc)}) from exc


@app.post("/startc", status_code=202)
async def startc() -> dict[str, str]:
    try:
        return await _start_workflow(
            ConversationWorkflow.run,
            "hi",
            True,
            workflow_id=f"conversation-{uuid.uuid4().hex}",
        )
    except Exception as exc:
        logging.getLogger(__name__).exception("conversation workflow submission failed")
        raise HTTPException(status_code=503, detail={"status": "ko", "error": str(exc)}) from exc


@app.post("/startc/{workflow_id}/resume", status_code=202)
async def resume_startc(workflow_id: str) -> dict[str, str]:
    try:
        temporal = await Client.connect(TEMPORAL_ADDRESS, namespace=TEMPORAL_NAMESPACE)
        handle = temporal.get_workflow_handle(workflow_id)
        await handle.signal(ConversationWorkflow.resume, "bye")
        return {"status": "accepted", "workflow_id": workflow_id, "message": "bye"}
    except Exception as exc:
        raise HTTPException(status_code=404, detail={"status": "ko", "error": str(exc)}) from exc


@app.get("/workflows/{workflow_id}")
@app.get("/start/{workflow_id}")
@app.get("/starta/{workflow_id}")
async def workflow_status(workflow_id: str) -> dict[str, object]:
    try:
        temporal = await Client.connect(TEMPORAL_ADDRESS, namespace=TEMPORAL_NAMESPACE)
        handle = temporal.get_workflow_handle(workflow_id)
        description = await handle.describe()
        status = description.status.name
        response: dict[str, object] = {"workflow_id": workflow_id, "status": status.lower()}
        # A query is dispatched to the workflow worker.  During a long-running
        # conversation activity it can wait behind the active workflow task,
        # which would make this HTTP status endpoint hang as well.  The
        # describe call above is sufficient while running; query state only
        # once the workflow can service it promptly.
        if status != "RUNNING":
            try:
                response.update(await handle.query(ConversationWorkflow.state))
            except Exception:
                pass
        if status == "COMPLETED":
            response["result"] = await handle.result()
        elif status in {"FAILED", "CANCELED", "TERMINATED", "TIMED_OUT"}:
            response["status"] = "failed"
            try:
                await handle.result()
            except Exception as failure:
                response["error"] = _failure_detail(failure)
        return response
    except Exception as exc:
        raise HTTPException(status_code=404, detail={"status": "ko", "error": str(exc)}) from exc


def run() -> None:
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8080)
