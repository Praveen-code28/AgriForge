import logging
from typing import Any, List, Optional

from crewai import Agent

from backend.app.llm.provider import get_llm
from backend.app.tools.service_tools import (
    DiseasePredictionTool,
    WeatherAnalysisTool,
    TreatmentKnowledgeTool,
    PredictionHistoryTool,
)
from backend.app.tools.trusted_search_tool import TrustedAgricultureSearchTool

logger = logging.getLogger(__name__)


class AgriForgeAgents:
    """
    Orchestrates the creation of specialized CrewAI agents for the AgriForge pipeline.
    
    Agents are designed to strictly respect deterministic results (DL disease prediction, 
    weather analysis) and use LLM/search capabilities only to supplement, synthesize, 
    and format the final farmer report. 
    """

    def __init__(
        self,
        disease_service: Optional[Any] = None,
        weather_service: Optional[Any] = None,
        treatment_service: Optional[Any] = None,
        prediction_repo: Optional[Any] = None,
        db: Optional[Any] = None,
    ):
        # LLM Provider initialization
        self.llm = get_llm()
        
        # Initialize deterministic internal tools
        self.disease_tool = (
            DiseasePredictionTool(disease_service=disease_service) 
            if disease_service 
            else None
        )
        self.weather_tool = (
            WeatherAnalysisTool(weather_service=weather_service) 
            if weather_service 
            else None
        )
        self.treatment_tool = (
            TreatmentKnowledgeTool(treatment_service=treatment_service) 
            if treatment_service 
            else None
        )
        self.history_tool = (
            PredictionHistoryTool(prediction_repo=prediction_repo, db=db) 
            if prediction_repo and db 
            else None
        )
        
        # Initialize external search tool safely
        # Network/API failures should not break the deterministic pipeline
        try:
            self.search_tool = TrustedAgricultureSearchTool()
        except Exception as e:
            logger.error(
                f"Failed to initialize TrustedAgricultureSearchTool: {e}. "
                "Web research will be disabled for this run."
            )
            self.search_tool = None

    def agronomist_agent(self) -> Agent:
        """Explains weather impact and environmental conditions."""
        tools: List[Any] = [self.search_tool] if self.search_tool else []
        
        return Agent(
            role="Agronomist",
            goal="Explain weather impact on disease spread in 2-3 sentences.",
            backstory=(
                "You are an agronomist. Use provided weather data only. "
                "Never change crop, disease, or confidence. "
                "Explain how current conditions affect disease spread."
            ),
            verbose=False,  # Disabled to reduce CrewAI overhead
            allow_delegation=False,
            llm=self.llm,
            tools=tools,
        )

    def plant_pathologist_agent(self) -> Agent:
        """Explains disease biology, symptoms, and severity."""
        tools: List[Any] = [self.search_tool] if self.search_tool else []
        
        return Agent(
            role="Plant Pathologist",
            goal="Explain disease biology, symptoms, severity, and why it occurs. Use provided knowledge base. Search ONLY if treatment is missing.",
            backstory=(
                "You are a plant pathologist. Use provided knowledge base data. "
                "Never invent pesticides or dosages. "
                "Search trusted sources ONLY when treatment is missing. "
                "Explain disease cause and progression."
            ),
            verbose=False,  # Disabled to reduce CrewAI overhead
            allow_delegation=False,
            llm=self.llm,
            tools=tools,
        )



    def farmer_advisor_agent(self) -> Agent:
        """Compiles the final farmer report."""
        return Agent(
            role="Farmer Advisor",
            goal="Generate final farmer report JSON with crop, disease, confidence, explanation, weather impact, immediate actions, 7-day plan, prevention, yield impact, economic impact, when to contact officer, references, summary.",
            backstory=(
                "You are a farmer advisor. Compile all previous agent outputs into a clear, actionable report. "
                "Never change crop, disease, or confidence. "
                "Use provided deterministic risk level. "
                "Estimate yield and economic impact based on disease severity. "
                "Output valid JSON matching the required schema."
            ),
            verbose=False,  # Disabled to reduce CrewAI overhead
            allow_delegation=False,
            llm=self.llm,
        )
