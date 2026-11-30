import asyncio
import logging

from temporalio.client import Client
from temporalio.worker import Worker

from .activities import run_agent, run_agentic, run_conversation_turn
from .config import TEMPORAL_ADDRESS, TEMPORAL_NAMESPACE, TEMPORAL_TASK_QUEUE
from .workflow import AgenticWorkflow, ConversationWorkflow, HelloWorkflow


async def main() -> None:
    delay = 1
    while True:
        try:
            client = await Client.connect(TEMPORAL_ADDRESS, namespace=TEMPORAL_NAMESPACE)
            logging.getLogger(__name__).info("connected to Temporal", extra={"address": TEMPORAL_ADDRESS})
            delay = 1
            async with Worker(
                client,
                task_queue=TEMPORAL_TASK_QUEUE,
                workflows=[HelloWorkflow, AgenticWorkflow, ConversationWorkflow],
                activities=[run_agent, run_agentic, run_conversation_turn],
            ):
                await asyncio.Future()
        except asyncio.CancelledError:
            raise
        except Exception:
            logging.getLogger(__name__).exception(
                "Temporal worker unavailable; retrying",
                extra={"address": TEMPORAL_ADDRESS, "retry_seconds": delay},
            )
            await asyncio.sleep(delay)
            delay = min(delay * 2, 30)


def run() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
