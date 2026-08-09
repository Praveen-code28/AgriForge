"""AgriForge multi-agent CrewAI orchestration.

Runs 3 agents sequentially with minimal context passing:
1. Agronomist (weather impact only)
2. Plant Pathologist (disease biology only)
3. Farmer Advisor (final formatting only)

Deterministic systems (DL, weather, knowledge base) remain the source of truth.
Agents only interpret their specific domain with minimal context.
"""

import asyncio
import json
import logging
import time
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


def _compute_deterministic_risk(
    disease: str,
    confidence: float,
    weather_result: Dict[str, Any],
    treatment_found: bool = True,
) -> tuple[str, list[str], str, str]:
    """Compute risk level deterministically based on confidence and weather.
    Returns: (risk_level, reasons, confidence_recommendation, confidence_explanation)

    Mirrors the escalation rule in report_synthesis.compute_risk: when no local
    treatment knowledge exists and the weather is adverse, the level is raised
    to CRITICAL so the farmer always gets the strongest signal.
    """
    if disease.lower() in ("healthy", "unknown", ""):
        return "LOW", ["No disease detected; crop appears healthy."], "High confidence prediction.", "Leaf texture and colour indicate healthy plant."
    
    reasons = [f"Active disease detected: {disease.replace('_', ' ')}."]
    
    # Confidence-based recommendation and explanation
    if confidence >= 0.90:
        conf_rec = "High confidence prediction. Proceed with treatment."
        conf_exp = "Lesion texture, colour, and pattern closely match training distribution."
    elif confidence >= 0.70:
        conf_rec = "Moderate confidence. Capture one additional leaf image for confirmation."
        conf_exp = "Symptoms match disease pattern but with some ambiguity. Additional image recommended."
    else:
        conf_rec = "Model uncertainty is moderate. Please upload another image before treatment."
        conf_exp = "Visible symptoms are unclear or atypical. Additional images needed for accurate diagnosis."
    
    if not isinstance(weather_result, dict) or weather_result.get("skipped"):
        reasons.append("Weather data unavailable; treat as moderate risk until confirmed.")
        level = "MODERATE"
    else:
        weather_analysis = weather_result.get("weather_analysis")
        if isinstance(weather_analysis, dict) and weather_analysis.get("risk_score") is not None:
            score = weather_analysis["risk_score"]
            reasons.append("Weather analysis indicates a risk score.")
        else:
            score = confidence * 100
            if isinstance(weather_result, dict) and "weather_analysis" in weather_result:
                reasons.append("Weather analysis provided no risk score; risk inferred from prediction confidence.")
            current = weather_result.get("current_weather", {}) or {}
            humidity = current.get("humidity")
            temperature = current.get("temperature")
            rainfall = current.get("rainfall", 0)
            if humidity and humidity > 70:
                score += 15
                reasons.append(f"High humidity ({humidity}%) favors disease spread.")
            if temperature and 20 <= temperature <= 30:
                score += 10
                reasons.append(f"Temperature ({temperature}°C) is optimal for disease development.")
            if rainfall and rainfall > 5:
                score += 15
                reasons.append(f"Recent rainfall ({rainfall}mm) increases infection risk.")

        # Determine risk level based on score thresholds
        if score >= 85:
            level = "CRITICAL"
        elif score >= 70:
            level = "HIGH"
        elif score >= 40:
            level = "MODERATE"
        else:
            level = "LOW"
            reasons.append("Current conditions are not highly favorable for disease spread.")

    if not treatment_found:
        reasons.append("No local treatment knowledge found; expert confirmation recommended.")
        if level == "HIGH":
            level = "CRITICAL"

    return level, reasons[:4], conf_rec, conf_exp


def _compute_economic_impact(
    disease: str,
    risk_level: str,
    confidence: float,
) -> tuple[str, str, str, str, str]:
    """Compute economic impact deterministically based on disease and risk.
    Returns: (yield_impact, economic_impact, severity, urgency, action_priority)
    """
    disease_lower = disease.lower().replace("_", " ")
    
    # Base yield impact by disease severity
    if "late blight" in disease_lower or "bacterial" in disease_lower:
        base_yield_loss = "30-50%" if risk_level in ["CRITICAL", "HIGH"] else "15-30%"
        base_economic = "$800-1500 per acre" if risk_level in ["CRITICAL", "HIGH"] else "$400-800 per acre"
        severity = "Severe" if risk_level in ["CRITICAL", "HIGH"] else "Moderate"
        urgency = "Immediate" if risk_level == "CRITICAL" else "Within 24 hours"
        action_priority = "Critical" if risk_level == "CRITICAL" else "High"
    elif "early blight" in disease_lower or "leaf mold" in disease_lower:
        base_yield_loss = "20-35%" if risk_level in ["CRITICAL", "HIGH"] else "10-20%"
        base_economic = "$500-1000 per acre" if risk_level in ["CRITICAL", "HIGH"] else "$250-500 per acre"
        severity = "Moderate" if risk_level in ["CRITICAL", "HIGH"] else "Mild"
        urgency = "Within 48 hours" if risk_level in ["CRITICAL", "HIGH"] else "Within 3 days"
        action_priority = "High" if risk_level in ["CRITICAL", "HIGH"] else "Medium"
    elif "septoria" in disease_lower or "spot" in disease_lower:
        base_yield_loss = "15-25%" if risk_level in ["CRITICAL", "HIGH"] else "5-15%"
        base_economic = "$300-600 per acre" if risk_level in ["CRITICAL", "HIGH"] else "$100-300 per acre"
        severity = "Moderate" if risk_level in ["CRITICAL", "HIGH"] else "Mild"
        urgency = "Within 3 days" if risk_level in ["CRITICAL", "HIGH"] else "Within 5 days"
        action_priority = "Medium" if risk_level in ["CRITICAL", "HIGH"] else "Low"
    else:
        base_yield_loss = "10-20%" if risk_level in ["CRITICAL", "HIGH"] else "5-10%"
        base_economic = "$200-500 per acre" if risk_level in ["CRITICAL", "HIGH"] else "$100-200 per acre"
        severity = "Mild" if risk_level in ["CRITICAL", "HIGH"] else "Minor"
        urgency = "Within 5 days" if risk_level in ["CRITICAL", "HIGH"] else "Within 7 days"
        action_priority = "Medium" if risk_level in ["CRITICAL", "HIGH"] else "Low"
    
    # Adjust by confidence
    if confidence < 0.70:
        base_yield_loss = f"5-10% (uncertain)"
        base_economic = "$100-300 per acre (uncertain)"
        severity = "Uncertain"
        urgency = "After confirmation"
        action_priority = "Low"
    
    return base_yield_loss, base_economic, severity, urgency, action_priority


def _build_disease_explanation(
    disease: str,
) -> str:
    """Build deterministic disease explanation.
    Returns: Explanation of cause, spread, symptoms, progression.
    """
    disease_lower = disease.lower().replace("_", " ")
    
    if "late blight" in disease_lower:
        return "Late blight is caused by Phytophthora infestans fungus. It spreads rapidly in cool, wet conditions through water splashes and wind. Symptoms include water-soaked lesions that turn brown-black with white mold on leaf undersides. Can destroy entire crop in 7-10 days if untreated."
    elif "early blight" in disease_lower:
        return "Early blight is caused by Alternaria solani fungus. It spreads through infected plant debris and wind-borne spores. Symptoms include dark concentric rings on leaves, stem cankers, and fruit rot. Progresses from lower leaves upward. Moderate spread rate."
    elif "leaf mold" in disease_lower:
        return "Leaf mold is caused by Passalora fulva fungus. It spreads rapidly in high humidity through air currents. Symptoms include pale green spots on upper leaf surface and yellow-gray mold on undersides. Affects older leaves first. Can reduce yield significantly."
    elif "septoria" in disease_lower or "spot" in disease_lower:
        return "Septoria leaf spot is caused by Septoria lycopersici fungus. Spreads through infected debris and splashing water. Symptoms include small circular spots with dark borders and gray centers. Starts on lower leaves during wet conditions. Slow to moderate spread."
    elif "bacterial" in disease_lower:
        return "Bacterial diseases spread through contaminated water, tools, and insects. Symptoms include water-soaked lesions, wilting, and cankers. Spread is rapid in warm, wet conditions. Difficult to control once established. Requires sanitation."
    elif "healthy" in disease_lower:
        return "No disease detected. Plant shows healthy characteristics with normal leaf color, texture, and growth patterns. Continue regular monitoring and maintenance."
    else:
        return "Disease detected. Consult local agricultural extension for specific identification and treatment recommendations. Monitor for spread and apply appropriate controls."


def _build_weather_intelligence(
    disease: str,
    weather_result: Dict[str, Any],
) -> str:
    """Build weather intelligence with specific values.
    Returns: Weather impact explanation with actual values.
    """
    if not isinstance(weather_result, dict) or weather_result.get("skipped"):
        return "Weather data unavailable. Monitor local conditions manually."
    
    current = weather_result.get("current_weather", {}) or {}
    humidity = current.get("humidity")
    temperature = current.get("temperature")
    condition = current.get("condition", "unknown")
    rainfall = current.get("rainfall", 0)
    
    disease_lower = disease.lower().replace("_", " ")
    
    # Build specific weather impact based on values
    parts = []
    
    if humidity is not None:
        if humidity > 85:
            parts.append(f"Current humidity is {humidity}%. This is very high and accelerates fungal spore germination and spread.")
        elif humidity > 70:
            parts.append(f"Current humidity is {humidity}%. This is moderately high and favors disease development.")
        else:
            parts.append(f"Current humidity is {humidity}%. This is below optimal for rapid fungal spread.")
    
    if temperature is not None:
        if 20 <= temperature <= 30:
            parts.append(f"Temperature is {temperature}°C, which is ideal for fungal disease development.")
        elif temperature < 15:
            parts.append(f"Temperature is {temperature}°C, which may slow disease progression.")
        else:
            parts.append(f"Temperature is {temperature}°C.")
    
    if rainfall and rainfall > 5:
        parts.append(f"Recent rainfall of {rainfall}mm increases infection risk through splashing and creates humid conditions.")
    
    if condition and condition.lower() in ["rain", "drizzle", "thunderstorm"]:
        parts.append(f"Current {condition} conditions favor disease spread. Avoid overhead irrigation.")
    
    if not parts:
        return "Weather conditions are currently neutral for disease spread."
    
    return " ".join(parts)


def _build_farmer_timeline(
    disease: str,
    risk_level: str,
    severity: str,
) -> dict[str, str]:
    """Build farmer action timeline deterministically.
    Returns: {today, tomorrow, within_3_days, within_7_days, if_ignored}
    """
    disease_lower = disease.lower().replace("_", " ")
    
    if risk_level == "CRITICAL":
        today = "Remove infected leaves immediately. Apply recommended fungicide."
        tomorrow = "Monitor treated areas. Reapply if rain occurred."
        within_3_days = "Inspect entire field for spread. Apply second treatment if needed."
        within_7_days = "Continue monitoring. Preventive spray on healthy plants."
        if_ignored = "Disease may spread to entire field within 7-10 days. Expected 30-50% yield loss."
    elif risk_level == "HIGH":
        today = "Remove visibly infected leaves. Prepare treatment application."
        tomorrow = "Apply first treatment. Mark affected areas for monitoring."
        within_3_days = "Check for new infections. Apply second treatment if spreading."
        within_7_days = "Continue weekly monitoring. Apply preventive measures."
        if_ignored = "Disease may spread significantly. Expected 20-35% yield loss."
    elif risk_level == "MODERATE":
        today = "Inspect field thoroughly. Remove any infected tissue."
        tomorrow = "Apply treatment if symptoms confirmed."
        within_3_days = "Monitor for spread. Apply preventive measures."
        within_7_days = "Continue monitoring. Maintain good field hygiene."
        if_ignored = "Slow spread possible. Expected 10-20% yield loss if untreated."
    else:
        today = "Continue routine monitoring."
        tomorrow = "Maintain good field practices."
        within_3_days = "Inspect for any new symptoms."
        within_7_days = "Continue regular monitoring schedule."
        if_ignored = "Minimal impact expected if conditions remain favorable."
    
    return {
        "today": today,
        "tomorrow": tomorrow,
        "within_3_days": within_3_days,
        "within_7_days": within_7_days,
        "if_ignored": if_ignored
    }


def _build_weather_context(weather_result: Dict[str, Any]) -> str:
    """Build minimal weather context for Agronomist agent."""
    if not isinstance(weather_result, dict) or weather_result.get("skipped"):
        return "Weather unavailable."
    
    current = weather_result.get("current_weather", {}) or {}
    temp = current.get("temperature")
    humidity = current.get("humidity")
    condition = current.get("condition", "unknown")
    
    parts = []
    if temp is not None:
        parts.append(f"{temp}°C")
    if humidity is not None:
        parts.append(f"{humidity}% humidity")
    if condition and condition != "unknown":
        parts.append(condition)
    
    return f"Weather: {', '.join(parts)}." if parts else "Weather unavailable."


def _build_compact_context(
    disease_result: Dict[str, Any],
    weather_result: Dict[str, Any],
    treatment_result: Dict[str, Any],
    risk_level: str,
    risk_reasons: list[str],
) -> str:
    """Build compact context string for agents (minimize tokens)."""
    primary = disease_result.get("primary", {}) or {}
    crop = primary.get("plant", "Unknown")
    disease = primary.get("disease", "Unknown")
    confidence = primary.get("confidence", 0.0)
    
    # Weather compact
    weather_bits = []
    if isinstance(weather_result, dict) and not weather_result.get("skipped"):
        current = weather_result.get("current_weather", {}) or {}
        weather_bits.append(f"temp={current.get('temperature')}C")
        weather_bits.append(f"humidity={current.get('humidity')}%")
        weather_bits.append(f"condition={current.get('condition', 'unknown')}")
    weather_str = ", ".join(weather_bits) if weather_bits else "unavailable"
    
    # Treatment compact
    treatment_found = bool(treatment_result.get("found"))
    treatment_str = "found" if treatment_found else "not found"
    
    context = (
        f"Crop: {crop}, Disease: {disease}, Confidence: {confidence:.2f}, "
        f"Weather: {weather_str}, Treatment: {treatment_str}, "
        f"Risk: {risk_level}"
    )
    return context


def _extract_treatment_summary(treatment_result: Dict[str, Any]) -> Dict[str, Any]:
    """Extract a minimal treatment section for the report.

    Deterministic knowledge base data is reused as-is; the LLM never invents
    actions or pesticide/dosage data (fallbacks are only placeholders when
    nothing is known). Chemical records are copied verbatim from the verified
    knowledge base and are never generated by an agent.
    """
    if not isinstance(treatment_result, dict):
        return {
            "found": False,
            "immediate_actions": [],
            "preventive_measures": [],
            "chemical_treatment": [],
            "chemical_verified": False,
            "verification_message": "",
        }
    t = treatment_result.get("treatment", {}) or {}
    plan = treatment_result.get("treatment_plan") or {}
    immediate: list[str] = []
    if isinstance(t, dict):
        immediate.extend(t.get("immediate_actions", []) or [])
    if not immediate:
        advice = treatment_result.get("farmer_advice") or treatment_result.get("message")
        if advice:
            immediate.append(str(advice))
    if not immediate:
        immediate = ["Consult a local extension officer."]

    summary: Dict[str, Any] = {
        "found": bool(treatment_result.get("found")),
        "immediate_actions": [str(a) for a in immediate],
        "preventive_measures": [str(p) for p in (treatment_result.get("prevention") or [])],
        "chemical_treatment": [c for c in (plan.get("chemical_treatment") or []) if isinstance(c, dict)],
        "chemical_verified": bool(plan.get("chemical_verified")),
        "verification_message": plan.get("verification_message") or "",
    }
    for key in (
        "plant_care",
        "environmental_management",
        "application_instructions",
        "usage_limits",
        "safety_precautions",
        "monitoring_schedule",
        "treatment_sources",
    ):
        summary[key] = [str(x) for x in (plan.get(key) or [])]
    summary["contact_expert_when"] = plan.get("contact_expert_when") or ""
    return summary


class AgriForgeCrew:
    def __init__(self, agents: Any):
        self.agents = agents
        self.last_report_source = "deterministic_fallback"
        self.last_timings = {}
        self.agent_execution_log = []
        
        # Audit CrewAI configuration on initialization
        self._audit_crewai_config()

    def _llm(self) -> Any:
        return getattr(self.agents, "llm", None)
    
    def _audit_crewai_config(self):
        """Audit CrewAI configuration to identify latency sources."""
        logger.info("CREWAI_CONFIG_AUDIT starting")
        
        # Check agent configuration
        if hasattr(self.agents, 'llm'):
            llm = self.agents.llm
            logger.info("CREWAI_LLM_CONFIG type=%s", type(llm).__name__)
            
            # Check for memory settings
            if hasattr(llm, 'memory'):
                logger.info("CREWAI_MEMORY enabled=True type=%s", type(llm.memory).__name__)
            else:
                logger.info("CREWAI_MEMORY enabled=False")
            
            # Check for verbose mode
            if hasattr(llm, 'verbose'):
                logger.info("CREWAI_VERBOSE enabled=%s", llm.verbose)
            
            # Check for temperature
            if hasattr(llm, 'temperature'):
                logger.info("CREWAI_TEMPERATURE value=%s", llm.temperature)
        
        # Check agent settings
        if hasattr(self.agents, 'agronomist_agent'):
            agent = self.agents.agronomist_agent()
            logger.info("CREWAI_AGENT agronomist verbose=%s allow_delegation=%s", 
                        getattr(agent, 'verbose', 'unknown'),
                        getattr(agent, 'allow_delegation', 'unknown'))
        
        logger.info("CREWAI_CONFIG_AUDIT completed")

    def _search_fn(self) -> Optional[Any]:
        tool = getattr(self.agents, "search_tool", None)
        if tool is None:
            return None

        def _run(query: str):
            raw = tool._run(query)
            try:
                data = json.loads(raw)
                return data.get("results", []) if isinstance(data, dict) else []
            except Exception:
                return []

        return _run

    def run(
        self,
        disease_result: Dict[str, Any],
        weather_result: Dict[str, Any],
        treatment_result: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Synchronous wrapper. Use run_async() from FastAPI endpoints."""
        return asyncio.run(
            self.run_async(disease_result, weather_result, treatment_result)
        )

    async def run_async(
        self,
        disease_result: Dict[str, Any],
        weather_result: Dict[str, Any],
        treatment_result: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Wrap execution with full traceback logging to avoid silent failures."""
        try:
            return await self._run_pipeline(disease_result, weather_result, treatment_result)
        except Exception as e:
            logger.exception("CREW_RUN_FAILED error=%s", str(e))
            raise

    async def _run_pipeline(
        self,
        disease_result: Dict[str, Any],
        weather_result: Dict[str, Any],
        treatment_result: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Run 3-agent CrewAI pipeline with minimal context passing."""
        t0 = time.perf_counter()
        
        primary = disease_result.get("primary", {}) or {}
        crop = primary.get("plant", "Unknown")
        disease = primary.get("disease", "Unknown")
        confidence = primary.get("confidence", 0.0)
        
        # Compute deterministic risk and confidence recommendation
        risk_level, risk_reasons, conf_rec, conf_exp = _compute_deterministic_risk(
            disease,
            confidence,
            weather_result,
            treatment_found=bool(treatment_result.get("found")),
        )
        
        # Compute economic impact
        yield_impact, economic_impact, severity, urgency, action_priority = _compute_economic_impact(disease, risk_level, confidence)
        
        # Build farmer action timeline
        timeline = _build_farmer_timeline(disease, risk_level, severity)
        
        # Build deterministic disease explanation
        disease_explanation = _build_disease_explanation(disease)
        
        # Build weather intelligence with specific values
        weather_intelligence = _build_weather_intelligence(disease, weather_result)
        
        logger.info("CREW_START crop=%s disease=%s confidence=%.2f", crop, disease, confidence)
        
        # Check if LLM is available
        llm = self._llm()
        if llm is None:
            logger.warning("LLM_UNAVAILABLE: Using deterministic fallback")
            self.last_report_source = "deterministic_fallback"
            total_time = time.perf_counter() - t0
            self.last_timings = {"crew_total": round(total_time, 3), "agent_execution": []}
            self.agent_execution_log = []
            return self._deterministic_fallback(
                disease_result, weather_result, treatment_result, risk_level, risk_reasons,
                conf_rec, conf_exp, yield_impact, economic_impact, severity, urgency, action_priority, timeline,
                disease_explanation, weather_intelligence
            )
        
        # Execute agents sequentially with minimal context passing
        agent_outputs = {}
        execution_log = []

        # Build minimal weather context for Agronomist
        weather_context = _build_weather_context(weather_result)
        assert crop, "crop must be defined"
        assert disease, "disease must be defined"
        assert confidence is not None, "confidence must be defined"
        
        # Agent 1: Agronomist - ONLY weather impact
        t1 = time.perf_counter()
        agronomist_prompt = f"Crop: {crop}, Disease: {disease}. {weather_context} Impact?"
        agronomist_result = await self._execute_llm_call(
            llm, "Explain weather impact. 1 sentence.", agronomist_prompt, timeout=8.0, agent_name="agronomist"
        )
        agronomist_time = time.perf_counter() - t1
        
        if agronomist_result is not None:
            agent_outputs["agronomist"] = agronomist_result
            execution_log.append({
                "agent": "agronomist",
                "status": "success",
                "time_ms": round(agronomist_time * 1000, 2)
            })
            logger.info("AGENT_SUCCESS agent=agronomist time=%.3fs", agronomist_time)
        else:
            execution_log.append({
                "agent": "agronomist",
                "status": "fallback",
                "time_ms": round(agronomist_time * 1000, 2),
                "fallback_reason": "timeout_or_error"
            })
            logger.warning("AGENT_FALLBACK agent=agronomist reason=timeout_or_error")
            agent_outputs["agronomist"] = weather_intelligence  # Use deterministic fallback
        
        # Agent 2: Plant Pathologist - ONLY disease biology
        t2 = time.perf_counter()
        pathologist_prompt = f"Crop: {crop}, Disease: {disease}. Biology?"
        pathologist_result = await self._execute_llm_call(
            llm, "Explain disease biology. 1 sentence.", pathologist_prompt, timeout=8.0, agent_name="plant_pathologist"
        )
        pathologist_time = time.perf_counter() - t2
        
        if pathologist_result is not None:
            agent_outputs["plant_pathologist"] = pathologist_result
            execution_log.append({
                "agent": "plant_pathologist",
                "status": "success",
                "time_ms": round(pathologist_time * 1000, 2)
            })
            logger.info("AGENT_SUCCESS agent=plant_pathologist time=%.3fs", pathologist_time)
        else:
            execution_log.append({
                "agent": "plant_pathologist",
                "status": "fallback",
                "time_ms": round(pathologist_time * 1000, 2),
                "fallback_reason": "timeout_or_error"
            })
            logger.warning("AGENT_FALLBACK agent=plant_pathologist reason=timeout_or_error")
            agent_outputs["plant_pathologist"] = disease_explanation  # Use deterministic fallback
        
        # Agent 3: Farmer Advisor - ONLY final formatting with minimal context
        t3 = time.perf_counter()
        advisor_context = (
            f"Crop: {crop}, Disease: {disease}, Confidence: {confidence:.0%}, Risk: {risk_level}. "
            f"W: {agent_outputs['agronomist'][:30]}. "
            f"D: {agent_outputs['plant_pathologist'][:30]}. "
        )
        advisor_prompt = f"{advisor_context} Summary?"
        advisor_result = await self._execute_llm_call(
            llm,
            "Farmer summary. 2 sentences. Never name or recommend any pesticide, "
            "product, or dosage unless it was explicitly provided to you as verified "
            "treatment data; otherwise advise consulting a local agricultural authority.",
            advisor_prompt,
            timeout=8.0,
            agent_name="farmer_advisor",
        )
        advisor_time = time.perf_counter() - t3
        
        if advisor_result is not None:
            agent_outputs["farmer_advisor"] = advisor_result
            execution_log.append({
                "agent": "farmer_advisor",
                "status": "success",
                "time_ms": round(advisor_time * 1000, 2)
            })
            logger.info("AGENT_SUCCESS agent=farmer_advisor time=%.3fs", advisor_time)
        else:
            execution_log.append({
                "agent": "farmer_advisor",
                "status": "fallback",
                "time_ms": round(advisor_time * 1000, 2),
                "fallback_reason": "timeout_or_error"
            })
            logger.warning("AGENT_FALLBACK agent=farmer_advisor reason=timeout_or_error")
            agent_outputs["farmer_advisor"] = f"{disease} detected with {confidence:.0%} confidence. {risk_level} risk. Follow treatment recommendations."
        
        total_time = time.perf_counter() - t0
        self.last_timings = {
            "crew_total": round(total_time, 3),
            "agent_execution": execution_log
        }
        self.agent_execution_log = execution_log
        
        # Determine source based on agent execution
        successful_agents = len([x for x in execution_log if x.get("status") == "success"])
        if successful_agents == 3:
            self.last_report_source = "crewai"
            logger.info("CREW_SUCCESS total_time=%.3fs agents=3", total_time)
        elif successful_agents > 0:
            self.last_report_source = "partial_crewai"
            logger.info("CREW_PARTIAL total_time=%.3fs agents=%d", total_time, successful_agents)
        else:
            self.last_report_source = "deterministic_fallback"
            logger.warning("CREW_FALLBACK total_time=%.3fs agents=0", total_time)

        # Build final report with deterministic core + agent outputs
        return self._build_final_report(
            disease_result, weather_result, treatment_result, risk_level, risk_reasons,
            conf_rec, conf_exp, yield_impact, economic_impact, severity, urgency, action_priority, timeline,
            disease_explanation, weather_intelligence, agent_outputs
        )
    
    
    
    async def _execute_llm_call(self, llm: Any, backstory: str, prompt: str, timeout: float = 8.0, agent_name: str = "unknown") -> Optional[str]:
        """Execute a single LLM call with timeout and detailed layer-by-layer instrumentation."""
        t_construct = time.perf_counter()
        
        # Measure prompt size
        backstory_chars = len(backstory)
        prompt_chars = len(prompt)
        total_chars = backstory_chars + prompt_chars
        estimated_tokens = total_chars // 4  # Rough estimate: 4 chars per token
        
        logger.info(
            "PROMPT_METRICS agent=%s backstory_chars=%d prompt_chars=%d total_chars=%d estimated_tokens=%d",
            agent_name, backstory_chars, prompt_chars, total_chars, estimated_tokens
        )
        logger.info("PROMPT_CONTENT agent=%s backstory='%s' prompt='%s'", agent_name, backstory, prompt)
        
        construct_time = time.perf_counter() - t_construct
        
        # Layer 1: Thread pool submission
        t_thread_start = time.perf_counter()
        
        try:
            # Layer 2: CrewAI LLM wrapper + LiteLLM + actual HTTP call
            t_llm_start = time.perf_counter()
            
            def _call():
                try:
                    return llm.call([
                        {"role": "system", "content": backstory},
                        {"role": "user", "content": prompt}
                    ])
                except TypeError:
                    return llm.call(backstory + "\n\n" + prompt)
            
            # Layer 3: asyncio.wait_for timeout enforcement
            result = await asyncio.wait_for(asyncio.to_thread(_call), timeout=timeout)
            
            thread_time = time.perf_counter() - t_thread_start
            llm_time = time.perf_counter() - t_llm_start
            result_chars = len(str(result)) if result else 0
            result_tokens = result_chars // 4
            
            logger.info(
                "LAYER_TIMINGS agent=%s construct_time=%.3fs thread_submit_time=%.3fs llm_wrapper_time=%.3fs total_time=%.3fs",
                agent_name, construct_time, thread_time, llm_time, construct_time + thread_time
            )
            logger.info(
                "LLM_METRICS agent=%s result_chars=%d result_tokens=%d",
                agent_name, result_chars, result_tokens
            )
            
            return str(result)
        except asyncio.TimeoutError:
            thread_time = time.perf_counter() - t_thread_start
            logger.warning(
                "TASK_TIMEOUT agent=%s timeout=%.1fs construct_time=%.3fs thread_time=%.3fs",
                agent_name, timeout, construct_time, thread_time
            )
            return None
        except Exception as e:
            thread_time = time.perf_counter() - t_thread_start
            logger.warning(
                "TASK_ERROR agent=%s error=%s construct_time=%.3fs thread_time=%.3fs",
                agent_name, str(e), construct_time, thread_time
            )
            return None
    
    def _build_final_report(
        self,
        disease_result: Dict[str, Any],
        weather_result: Dict[str, Any],
        treatment_result: Dict[str, Any],
        risk_level: str,
        risk_reasons: list[str],
        conf_rec: str,
        conf_exp: str,
        yield_impact: str,
        economic_impact: str,
        severity: str,
        urgency: str,
        action_priority: str,
        timeline: dict[str, str],
        disease_explanation: str,
        weather_intelligence: str,
        agent_outputs: Dict[str, str],
    ) -> Dict[str, Any]:
        """Build final report combining deterministic core with agent outputs."""
        from backend.app.services import report_synthesis

        primary = disease_result.get("primary", {}) or {}
        crop = primary.get("plant", "Unknown")
        disease = primary.get("disease", "Unknown")
        confidence = primary.get("confidence", 0.0)

        # Deterministic base provides required AIReport fields (weather,
        # if_untreated) that the agent outputs do not produce.
        base = report_synthesis.build_deterministic_report(
            disease_result, weather_result, treatment_result
        )

        report = {
            "crop": crop,
            "disease": {"name": disease, "confidence": confidence},
            "weather": base["weather"],
            "risk": {"level": risk_level, "reasons": risk_reasons},
            "if_untreated": base["if_untreated"],
            "confidence_recommendation": conf_rec,
            "confidence_explanation": conf_exp,
            "yield_impact": yield_impact,
            "economic_impact": economic_impact,
            "severity": severity,
            "urgency": urgency,
            "action_priority": action_priority,
            "timeline": timeline,
            "disease_explanation": disease_explanation,
            "weather_impact": weather_intelligence,
            "treatment": _extract_treatment_summary(treatment_result),
            "farmer_summary": agent_outputs.get("farmer_advisor", "See treatment recommendations."),
            "ai_reasoning": {
                "agronomist": agent_outputs.get("agronomist", weather_intelligence),
                "plant_pathologist": agent_outputs.get("plant_pathologist", disease_explanation),
                "farmer_advisor": agent_outputs.get("farmer_advisor", "Deterministic fallback")
            },
            "references": [
                {"source": "Deep Learning", "field": "crop, disease, confidence"},
                {"source": "Weather Analysis", "field": "weather conditions"},
                {"source": "Knowledge Base", "field": "treatment recommendations"},
                {"source": "CrewAI", "field": "multi-agent synthesis"}
            ]
        }
        return report
    
    def _deterministic_fallback(
        self,
        disease_result: Dict[str, Any],
        weather_result: Dict[str, Any],
        treatment_result: Dict[str, Any],
        risk_level: str,
        risk_reasons: list[str],
        conf_rec: str,
        conf_exp: str,
        yield_impact: str,
        economic_impact: str,
        severity: str,
        urgency: str,
        action_priority: str,
        timeline: dict[str, str],
        disease_explanation: str,
        weather_intelligence: str,
    ) -> Dict[str, Any]:
        """Generate deterministic fallback report."""
        from backend.app.services import report_synthesis
        
        report = report_synthesis.build_deterministic_report(
            disease_result, weather_result, treatment_result
        )
        # Override with deterministic calculations
        report["risk"] = {"level": risk_level, "reasons": risk_reasons}
        report["confidence_recommendation"] = conf_rec
        report["confidence_explanation"] = conf_exp
        report["yield_impact"] = yield_impact
        report["economic_impact"] = economic_impact
        report["severity"] = severity
        report["urgency"] = urgency
        report["action_priority"] = action_priority
        report["timeline"] = timeline
        report["disease_explanation"] = disease_explanation
        report["weather_impact"] = weather_intelligence
        report["treatment"] = _extract_treatment_summary(treatment_result)
        report["ai_reasoning"] = {
            "agronomist": weather_intelligence,
            "plant_pathologist": disease_explanation,
            "farmer_advisor": "Deterministic fallback - compiled from knowledge base"
        }
        report["references"] = [
            {"source": "Deep Learning", "field": "crop, disease, confidence"},
            {"source": "Weather Analysis", "field": "weather conditions"},
            {"source": "Knowledge Base", "field": "treatment recommendations"}
        ]
        return report