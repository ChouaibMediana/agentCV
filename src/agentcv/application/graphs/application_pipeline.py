from __future__ import annotations

from typing import Any, TypedDict

from agentcv.application.use_cases.process_offer import ProcessOfferUseCase
from agentcv.application.use_cases.search_jobs import SearchJobsUseCase
from agentcv.config.logging import get_logger
from agentcv.config.settings import Settings, get_settings
from agentcv.domain.entities.models import Application, JobOffer

logger = get_logger(__name__)


class PipelineState(TypedDict, total=False):
    query: str
    locations: list[str]
    limit_per_source: int
    offers: list[JobOffer]
    unique_offers: list[JobOffer]
    applications: list[Application]
    results: list[dict[str, Any]]
    recipient_email: str | None


async def fetch_jobs(state: PipelineState) -> PipelineState:
    uc = SearchJobsUseCase()
    offers = await uc.execute(
        state.get("query") or get_settings().default_query,
        state.get("locations") or get_settings().location_list,
        state.get("limit_per_source") or 10,
    )
    return {**state, "offers": offers}


async def dedupe(state: PipelineState) -> PipelineState:
    seen: set[str] = set()
    unique: list[JobOffer] = []
    for offer in state.get("offers") or []:
        h = offer.content_hash or offer.compute_hash()
        if h in seen:
            continue
        seen.add(h)
        unique.append(offer)
    logger.info("dedupe_done", before=len(state.get("offers") or []), after=len(unique))
    return {**state, "unique_offers": unique}


async def process_offers(state: PipelineState) -> PipelineState:
    settings = get_settings()
    uc = ProcessOfferUseCase(settings)
    results: list[dict[str, Any]] = []
    applications: list[Application] = []
    offers = state.get("unique_offers") or []
    max_n = settings.max_offers_to_process if settings.fast_mode else len(offers)
    for offer in offers[:max_n]:
        result = await uc.execute(offer, recipient_email=state.get("recipient_email"))
        results.append(
            {
                "offer_id": str(offer.id),
                "title": offer.title,
                "company": offer.company,
                "score": result["score"].model_dump() if result.get("score") else None,
                "status": result["application"].status.value,
                "send_result": result.get("send_result"),
            }
        )
        applications.append(result["application"])
    return {**state, "results": results, "applications": applications}


def build_application_graph():
    """Build LangGraph pipeline when langgraph is available; else return a simple runner."""
    try:
        from langgraph.graph import END, StateGraph

        graph = StateGraph(dict)
        graph.add_node("fetch_jobs", fetch_jobs)
        graph.add_node("dedupe", dedupe)
        graph.add_node("process_offers", process_offers)
        graph.set_entry_point("fetch_jobs")
        graph.add_edge("fetch_jobs", "dedupe")
        graph.add_edge("dedupe", "process_offers")
        graph.add_edge("process_offers", END)
        return graph.compile()
    except Exception as exc:  # noqa: BLE001
        logger.warning("langgraph_unavailable_fallback", error=str(exc))
        return None


class ApplicationPipeline:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.graph = build_application_graph()

    async def run(
        self,
        query: str | None = None,
        locations: list[str] | None = None,
        limit_per_source: int = 10,
        recipient_email: str | None = None,
    ) -> dict[str, Any]:
        state: PipelineState = {
            "query": query or self.settings.default_query,
            "locations": locations or self.settings.location_list,
            "limit_per_source": limit_per_source,
            "recipient_email": recipient_email,
        }
        if self.graph is not None:
            final = await self.graph.ainvoke(state)
            return {
                "offers": len(final.get("offers") or []),
                "unique": len(final.get("unique_offers") or []),
                "results": final.get("results") or [],
            }
        state = await fetch_jobs(state)
        state = await dedupe(state)
        state = await process_offers(state)
        return {
            "offers": len(state.get("offers") or []),
            "unique": len(state.get("unique_offers") or []),
            "results": state.get("results") or [],
        }
