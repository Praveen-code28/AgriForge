import logging
import sys
import time
from typing import Any
from sqlalchemy.orm import Session
import uuid

from starlette.concurrency import run_in_threadpool

from backend.app.core.exceptions import ImageProcessingError
from backend.app.services import report_synthesis
from backend.app.services.analysis_service import AnalysisService

logger = logging.getLogger(__name__)


class RequestMetrics:
    """Track request-level metrics for production monitoring."""
    def __init__(self, request_id: str):
        self.request_id = request_id
        self.start_time = time.perf_counter()
        self.dl_time = 0.0
        self.weather_time = 0.0
        self.knowledge_time = 0.0
        self.crewai_time = 0.0
        self.total_time = 0.0
        self.agents_executed = 0
        self.agents_failed = 0
        self.fallback_used = False
        self.llm_available = False
        self.search_available = False
        self.report_source = "unknown"
    
    def to_dict(self) -> dict:
        self.total_time = time.perf_counter() - self.start_time
        return {
            "request_id": self.request_id,
            "dl_time_ms": round(self.dl_time * 1000, 2),
            "weather_time_ms": round(self.weather_time * 1000, 2),
            "knowledge_time_ms": round(self.knowledge_time * 1000, 2),
            "crewai_time_ms": round(self.crewai_time * 1000, 2),
            "total_time_ms": round(self.total_time * 1000, 2),
            "agents_executed": self.agents_executed,
            "agents_failed": self.agents_failed,
            "fallback_used": self.fallback_used,
            "llm_available": self.llm_available,
            "search_available": self.search_available,
            "report_source": self.report_source,
        }


class AIAnalysisService:
    def __init__(self, analysis_service: AnalysisService, db: Session, prediction_repo: Any = None):
        self.analysis_service = analysis_service
        self.db = db
        self.crew_available = False
        self._request_metrics: dict[str, RequestMetrics] = {}
        
        try:
            from backend.app.agents.agriforge_agents import AgriForgeAgents
            from backend.app.crew.agriforge_crew import AgriForgeCrew
            
            self.agents = AgriForgeAgents(
                disease_service=analysis_service.disease_service,
                weather_service=analysis_service.weather_service,
                treatment_service=analysis_service.treatment_service,
                prediction_repo=prediction_repo,
                db=db,
            )
            self.crew = AgriForgeCrew(self.agents)
            self.crew_available = True
        except Exception as e:
            sys.stderr.write(f"Warning: CrewAI is not available: {e}. Using deterministic AI report fallback.\n")
            self.agents = None
            self.crew = None

    async def complete_ai_analysis(
        self,
        image_path: str,
        lat: float | None = None,
        lon: float | None = None,
        address: str | None = None,
    ) -> dict[str, Any]:
        """Run full AI analysis with CrewAI orchestration."""
        request_id = str(uuid.uuid4())[:8]
        metrics = RequestMetrics(request_id)
        # Bound the in-memory metrics store so long-running processes cannot
        # grow it without limit.
        self.clear_old_metrics()
        self._request_metrics[request_id] = metrics
        
        logger.info("REQUEST_START request_id=%s image=%s", request_id, image_path)
        
        t0 = time.perf_counter()
        
        # 1. Run deterministic pipeline (source of truth). It is synchronous and
        # CPU/network bound, so keep it off the event loop.
        try:
            base_results = await run_in_threadpool(
                self.analysis_service.complete_analysis, image_path, lat, lon, address
            )
        except ImageProcessingError:
            # Client-caused image problems stay a 400 (handled in main.py).
            raise
        except Exception as e:
            # If the core deterministic pipeline fails, we have to raise. Do not
            # embed the original exception (may contain internal file paths) in
            # the message surfaced to the client.
            logger.error("REQUEST_ERROR request_id=%s error=%s", request_id, e)
            raise RuntimeError("Core analysis failed") from e
        deterministic_time = round(time.perf_counter() - t0, 3)
        metrics.dl_time = deterministic_time

        disease_result = base_results["disease"]
        treatment_result = base_results["treatment"]
        weather_result = base_results["weather"]

        # 2. CrewAI multi-agent synthesis with deterministic fallback.
        source = "deterministic_fallback"
        timings: dict[str, Any] = {"deterministic": deterministic_time}
        agent_execution_log = []
        
        metrics.llm_available = self.crew_available
        
        if self.crew_available and self.crew is not None:
            try:
                t_crew = time.perf_counter()
                ai_report = await self.crew.run_async(disease_result, weather_result, treatment_result)
                metrics.crewai_time = time.perf_counter() - t_crew
                source = getattr(self.crew, "last_report_source", "deterministic_fallback")
                timings.update(getattr(self.crew, "last_timings", {}) or {})
                agent_execution_log = getattr(self.crew, "agent_execution_log", [])
                metrics.agents_executed = len([x for x in agent_execution_log if x.get("status") == "success"])
                metrics.agents_failed = len([x for x in agent_execution_log if x.get("status") in ["fallback", "error"]])
                metrics.fallback_used = source != "crewai"
            except Exception as e:
                logger.warning("AI synthesis failed request_id=%s: %s. Using deterministic report.", request_id, e)
                ai_report = report_synthesis.build_deterministic_report(
                    disease_result, weather_result, treatment_result
                )
                source = "deterministic_fallback"
                metrics.fallback_used = True
        else:
            ai_report = report_synthesis.build_deterministic_report(
                disease_result, weather_result, treatment_result
            )
            metrics.fallback_used = True
        
        metrics.report_source = source

        timings["total_analysis"] = round(time.perf_counter() - t0, 3)
        logger.info(
            "REQUEST_COMPLETE request_id=%s source=%s total_time=%.3fs agents_executed=%d",
            request_id, source, timings["total_analysis"], metrics.agents_executed
        )

        # 3. Format final response
        return {
            "disease": disease_result,
            "treatment": treatment_result,
            "weather": weather_result,
            "combined": base_results["combined"],
            "ai_report": ai_report,
            "ai_report_source": source,
            "timings": timings,
            "agent_execution_log": agent_execution_log,
            "request_id": request_id,
            "metrics": metrics.to_dict(),
        }
    
    def get_request_metrics(self, request_id: str) -> dict[str, Any] | None:
        """Get metrics for a specific request."""
        metrics = self._request_metrics.get(request_id)
        return metrics.to_dict() if metrics else None
    
    def clear_old_metrics(self, max_age_seconds: int = 3600, max_entries: int = 500):
        """Drop stale metrics and cap the store size."""
        current_time = time.perf_counter()
        to_remove = [
            rid for rid, m in self._request_metrics.items()
            if current_time - m.start_time > max_age_seconds
        ]
        for rid in to_remove:
            del self._request_metrics[rid]

        overflow = len(self._request_metrics) - max_entries
        if overflow > 0:
            oldest = sorted(
                self._request_metrics.items(), key=lambda item: item[1].start_time
            )
            for rid, _ in oldest[:overflow]:
                del self._request_metrics[rid]

