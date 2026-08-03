import logging
from typing import Any

from crewai import Task
from pydantic import BaseModel

logger = logging.getLogger(__name__)


class AgriForgeTasks:
    def __init__(self, agents: Any):
        self.agents = agents

    def agronomist_task(self, context: str) -> Task:
        return Task(
            description=(
                "Context: {context}\n"
                "Explain weather impact on disease spread in 2-3 sentences. "
                "Use provided weather data only. Never change crop, disease, or confidence."
            ),
            expected_output="Weather impact explanation (2-3 sentences).",
            agent=self.agents.agronomist_agent(),
        )

    def plant_pathologist_task(self, context: str) -> Task:
        return Task(
            description=(
                "Context: {context}\n"
                "Explain disease biology, symptoms, severity, and why it occurs. "
                "Use provided knowledge base. Search trusted sources ONLY if treatment is missing. "
                "Never invent pesticides or dosages."
            ),
            expected_output="Disease explanation with biology, symptoms, severity, and cause.",
            agent=self.agents.plant_pathologist_agent(),
        )



    def farmer_advisor_task(self, context: str) -> Task:
        return Task(
            description=(
                "Context: {context}\n"
                "Generate final farmer report JSON with: crop, disease, confidence, disease explanation, "
                "weather impact, immediate actions, 7-day plan, prevention, yield impact, economic impact, "
                "when to contact officer, references, farmer summary. "
                "Never change crop, disease, or confidence. Use provided deterministic risk level. "
                "Estimate yield and economic impact based on disease severity. Output valid JSON."
            ),
            expected_output=(
                "JSON with: crop, disease, confidence, disease_explanation, weather_impact, "
                "immediate_actions, next_7days, prevention, yield_impact, economic_impact, "
                "contact_officer_when, references, farmer_summary."
            ),
            agent=self.agents.farmer_advisor_agent(),
        )
