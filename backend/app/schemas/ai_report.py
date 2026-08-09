from typing import List, Literal, Dict
from pydantic import BaseModel, Field


class AIReportDisease(BaseModel):
    name: str = Field(..., description="The name of the detected disease.")
    confidence: float = Field(..., description="The confidence score of the disease prediction, from 0.0 to 1.0.")


class AIReportWeather(BaseModel):
    summary: str = Field(..., description="A brief summary of current weather conditions.")
    impact: str = Field(..., description="Explanation of how the weather impacts the disease progression.")


class AIReportRisk(BaseModel):
    # Enforce strict validation to prevent LLM hallucinations of arbitrary risk levels
    level: Literal["LOW", "MODERATE", "HIGH", "CRITICAL", "UNKNOWN"] = Field(
        ..., description="The assessed risk level to the crop."
    )
    reasons: List[str] = Field(..., description="A list of reasons justifying the assigned risk level.")


class VerifiedChemical(BaseModel):
    """A chemical treatment entry that has been verified against an official
    source (e.g., a national pesticide register or label). Never populated by
    an LLM; only by the deterministic knowledge base.
    """
    active_ingredient: str = Field(..., description="Active ingredient name.")
    product_name: str = Field(default="", description="Commercial product name, if known.")
    registration_status: str = Field(default="", description="e.g. Registered / Provisional / International reference.")
    approved_country: List[str] = Field(default_factory=list, description="Countries where the product is registered/approved.")
    approved_crop: List[str] = Field(default_factory=list, description="Crops for which use is approved.")
    approved_disease: List[str] = Field(default_factory=list, description="Target diseases for which use is approved.")
    application_rate: str = Field(default="", description="Label application rate.")
    water_volume: str = Field(default="", description="Label water/volume rate.")
    application_method: str = Field(default="", description="e.g. Foliar spray.")
    spray_interval: str = Field(default="", description="Label spray interval.")
    maximum_applications: str = Field(default="", description="Label maximum number of applications per season.")
    pre_harvest_interval: str = Field(default="", description="Label pre-harvest interval (PHI).")
    re_entry_interval: str = Field(default="", description="Label re-entry interval (REI).")
    ppe_requirements: List[str] = Field(default_factory=list, description="Required protective equipment from the label.")
    mixing_restrictions: List[str] = Field(default_factory=list, description="Label mixing/compatibility restrictions.")
    rotation_requirements: List[str] = Field(default_factory=list, description="Resistance-management rotation requirements.")
    source_name: str = Field(default="", description="Publishing authority (e.g., CIB&RC, FAO).")
    source_document: str = Field(default="", description="Document or label reference.")
    source_url: str = Field(default="", description="Direct URL of the source.")
    source_date: str = Field(default="", description="Publication/label date.")
    verification_date: str = Field(default="", description="When the record was verified into the KB.")


class AIReportTreatment(BaseModel):
    immediate_actions: List[str] = Field(..., description="Immediate actions the farmer should take.")
    preventive_measures: List[str] = Field(..., description="Preventive measures for future seasons.")
    plant_care: List[str] = Field(default_factory=list, description="Non-chemical plant care measures.")
    environmental_management: List[str] = Field(default_factory=list, description="Environmental/humidity/wetness management.")
    chemical_treatment: List[VerifiedChemical] = Field(
        default_factory=list,
        description="Only pesticide records verified against official sources. Empty means none are verified.",
    )
    chemical_verified: bool = Field(default=False, description="Whether any chemical treatment was verified for this crop/disease/location.")
    verification_message: str = Field(
        default="",
        description="Evidence status: either confirmation of verification or the explicit non-authorization warning.",
    )
    application_instructions: List[str] = Field(default_factory=list, description="Label-derived application instructions.")
    usage_limits: List[str] = Field(default_factory=list, description="Label-derived limits (PHI, REI, max applications, rotations).")
    safety_precautions: List[str] = Field(default_factory=list, description="Label-derived safety precautions (PPE, handling).")
    monitoring_schedule: List[str] = Field(default_factory=list, description="How often and when to monitor.")
    contact_expert_when: str = Field(default="", description="When to contact a local agricultural expert.")
    treatment_sources: List[str] = Field(default_factory=list, description="Human-readable source citations for the treatment plan.")


class AIReportSource(BaseModel):
    organization: str = Field(..., description="The organization publishing the source (e.g., FAO, ICAR).")
    title: str = Field(..., description="The title of the article or document.")
    url: str = Field(..., description="The exact URL of the source.")
    retrieved_at: str = Field(..., description="ISO timestamp of when the information was retrieved.")


class AIReport(BaseModel):
    crop: str = Field(..., description="The name of the crop being analyzed.")
    disease: AIReportDisease = Field(..., description="Details of the disease prediction.")
    weather: AIReportWeather = Field(..., description="Weather analysis and impact.")
    risk: AIReportRisk = Field(..., description="Risk assessment level and reasons.")
    treatment: AIReportTreatment = Field(..., description="Treatment and prevention plan.")
    maintenance: List[str] = Field(default_factory=list, description="General maintenance tasks for the crop.")
    if_untreated: str = Field(..., description="What happens if the disease is left untreated.")
    additional_research: List[str] = Field(default_factory=list, description="Additional researched information on the disease.")
    farmer_summary: str = Field(..., description="A highly readable, actionable summary for the farmer.")
    sources: List[AIReportSource] = Field(default_factory=list, description="Citations from trusted agricultural sources.")
    references: List[Dict[str, str]] = Field(
        default_factory=list,
        description="Short display badges (e.g. source/field) rendered by the frontend. Kept so the crew report's citations survive response-model serialization.",
    )
    # New fields for enhanced report
    disease_explanation: str = Field(default="", description="Explanation of disease biology, symptoms, and cause.")
    weather_impact: str = Field(default="", description="Detailed explanation of how current weather affects disease spread.")
    next_7days: List[str] = Field(default_factory=list, description="Action plan for the next 7 days.")
    yield_impact: str = Field(default="", description="Estimated impact on crop yield.")
    economic_impact: str = Field(default="", description="Estimated economic loss if untreated.")
    contact_officer_when: str = Field(default="", description="When to contact an agricultural extension officer.")
    confidence_recommendation: str = Field(default="", description="Recommendation based on prediction confidence.")
    confidence_explanation: str = Field(default="", description="Explanation of why confidence is high/low.")
    ai_reasoning: Dict[str, str] = Field(default_factory=dict, description="Agent reasoning for explainability.")
    severity: str = Field(default="", description="Disease severity level.")
    urgency: str = Field(default="", description="Recommended urgency of action.")
    action_priority: str = Field(default="", description="Priority level for action.")
    timeline: Dict[str, str] = Field(default_factory=dict, description="Farmer action timeline (today, tomorrow, 3 days, 7 days, if ignored).")
