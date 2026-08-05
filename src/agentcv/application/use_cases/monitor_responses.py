from __future__ import annotations

from agentcv.adapters.email import IMAPResponseMonitor
from agentcv.adapters.llm import OpenAILLMAdapter
from agentcv.config.logging import get_logger
from agentcv.domain.entities.models import ResponseRecord

logger = get_logger(__name__)


class MonitorResponsesUseCase:
    def __init__(
        self,
        monitor: IMAPResponseMonitor | None = None,
        llm: OpenAILLMAdapter | None = None,
    ) -> None:
        self.monitor = monitor or IMAPResponseMonitor()
        self.llm = llm or OpenAILLMAdapter()

    async def execute(self, limit: int = 20) -> list[ResponseRecord]:
        messages = await self.monitor.fetch_unread(limit=limit)
        records: list[ResponseRecord] = []
        for msg in messages:
            classification = await self.llm.classify_response(msg.get("subject", ""), msg.get("body", ""))
            record = ResponseRecord(
                from_address=msg.get("from", ""),
                subject=msg.get("subject", ""),
                body_preview=(msg.get("body") or "")[:500],
                classification=classification,
                notified=True,
            )
            records.append(record)
            logger.info(
                "response_classified",
                classification=classification.value,
                subject=record.subject,
            )
        return records
