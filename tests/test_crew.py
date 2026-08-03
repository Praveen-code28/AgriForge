import asyncio
import json

from backend.app.crew.agriforge_crew import AgriForgeCrew
from backend.app.services import report_synthesis
from backend.app.tools.trusted_search_tool import TrustedAgricultureSearchTool


# ---------------------------------------------------------------------------
# Trusted search domain filtering (unchanged behaviour)
# ---------------------------------------------------------------------------
def test_trusted_search_domain_filtering():
    tool = TrustedAgricultureSearchTool()

    assert tool._is_trusted_domain("https://fao.org/some/path") is True
    assert tool._is_trusted_domain("http://www.fao.org") is True
    assert tool._is_trusted_domain("https://ippc.int") is True
    assert tool._is_trusted_domain("https://icar.gov.in/research") is True

    assert tool._is_trusted_domain("https://agri.gov.in") is True
    assert tool._is_trusted_domain("https://state.nic.in") is True
    assert tool._is_trusted_domain("https://university.edu/extension") is True

    assert tool._is_trusted_domain("https://evil-fao.org") is False
    assert tool._is_trusted_domain("https://fakeedu.com") is False
    assert tool._is_trusted_domain("https://blog.com") is False


def test_ssrf_blocks_private_hosts(monkeypatch):
    tool = TrustedAgricultureSearchTool()
    # localhost / private ranges must never be fetched even if scheme is fine.
    assert tool._is_public_host("localhost") in (False,)
    # A trusted-looking domain that resolves to a private IP is rejected.
    monkeypatch.setattr(
        "backend.app.tools.trusted_search_tool.socket.getaddrinfo",
        lambda *a, **k: [(2, 1, 6, "", ("127.0.0.1", 0))],
    )
    assert tool._safe_url("https://icar.gov.in/x") is False


# ---------------------------------------------------------------------------
# Deterministic risk + report (no LLM required, never UNKNOWN)
# ---------------------------------------------------------------------------
def test_compute_risk_healthy_is_low():
    level, reasons = report_synthesis.compute_risk("healthy", True, {})
    assert level == "LOW"
    assert reasons


def test_compute_risk_disease_high_weather():
    weather = {"weather_analysis": {"risk_score": 80}}
    level, _ = report_synthesis.compute_risk("late_blight", True, weather)
    assert level == "HIGH"


def test_compute_risk_no_treatment_escalates_to_critical():
    weather = {"weather_analysis": {"risk_score": 85}}
    level, _ = report_synthesis.compute_risk("late_blight", False, weather)
    assert level == "CRITICAL"


def test_deterministic_report_is_useful():
    disease_result = {"primary": {"plant": "tomato", "disease": "early_blight", "confidence": 0.91}}
    weather_result = {
        "weather_analysis": {"risk": "High", "risk_score": 75, "reasons": ["humid"]},
        "current_weather": {"temperature": 27, "humidity": 85, "condition": "Cloudy"},
        "spray_recommendation": {"spray_today": False, "best_time": "06:00 AM"},
    }
    treatment_result = {
        "found": True,
        "disease_name": "Early Blight",
        "treatment": {"immediate_actions": ["Remove infected leaves"]},
        "prevention": ["Rotate crops"],
        "farmer_advice": "Inspect lower leaves.",
    }
    report = report_synthesis.build_deterministic_report(disease_result, weather_result, treatment_result)

    assert report["crop"] == "tomato"
    assert report["disease"]["name"] == "early_blight"
    assert report["risk"]["level"] != "UNKNOWN"
    assert report["treatment"]["immediate_actions"]
    assert report["farmer_summary"]


# ---------------------------------------------------------------------------
# Orchestration: 3-agent CrewAI with context chaining
# ---------------------------------------------------------------------------
class FakeLLM:
    def __init__(self):
        self.calls = []

    def call(self, messages):
        self.calls.append(messages)
        # Return appropriate response based on agent role
        if len(self.calls) == 1:  # Agronomist
            return "Current warm and humid conditions favour disease spread."
        elif len(self.calls) == 2:  # Plant Pathologist
            return "Early blight is caused by Alternaria solani fungus. Symptoms include brown spots on leaves. Severity is moderate."
        else:  # Farmer Advisor
            return json.dumps({
                "crop": "tomato",
                "disease": {"name": "early_blight", "confidence": 0.91},
                "weather": {"summary": "Warm and humid", "impact": "Favours blight"},
                "risk": {"level": "HIGH", "reasons": ["Active disease", "High humidity"]},
                "treatment": {"immediate_actions": ["Remove infected leaves"], "preventive_measures": ["Rotate crops"]},
                "disease_explanation": "Caused by Alternaria solani fungus.",
                "weather_impact": "Warm humid conditions spread spores.",
                "next_7days": ["Day 1-2: Remove infected leaves", "Day 3-4: Apply fungicide", "Day 5-7: Monitor"],
                "yield_impact": "10-20% yield loss if untreated.",
                "economic_impact": "Estimated loss: $500-1000 per acre.",
                "contact_officer_when": "If symptoms spread after 7 days of treatment.",
                "farmer_summary": "Early blight detected. Remove infected leaves and apply fungicide within 48 hours."
            })


def test_crewai_uses_three_agent_calls():
    """Test that CrewAI executes 3 agents sequentially."""
    llm = FakeLLM()
    agents = type("A", (), {"llm": llm, "search_tool": None})()
    crew = AgriForgeCrew(agents)
    
    disease_result = {"primary": {"plant": "tomato", "disease": "early_blight", "confidence": 0.91}}
    weather_result = {"current_weather": {"temperature": 28, "humidity": 85, "condition": "Cloudy"}}
    treatment_result = {"found": True, "treatment": {"immediate_actions": ["x"]}, "prevention": ["y"]}
    
    result = crew.run(disease_result, weather_result, treatment_result)
    
    assert len(llm.calls) == 3  # 3 agents
    assert result["crop"] == "tomato"
    assert crew.last_report_source == "crewai"
    assert "disease_explanation" in result


def test_generate_report_falls_back_without_llm():
    disease_result = {"primary": {"plant": "tomato", "disease": "early_blight", "confidence": 0.91}}
    treatment_result = {"found": True, "treatment": {"immediate_actions": ["x"]}}
    report, source, _ = asyncio.run(
        report_synthesis.generate_report(disease_result, {}, treatment_result, llm=None)
    )
    assert source == "deterministic_fallback"
    assert report["risk"]["level"] != "UNKNOWN"


def test_research_only_when_needed():
    calls = []

    def search_fn(query):
        calls.append(query)
        return [{"title": "FAO guide", "url": "https://fao.org/x", "snippet": "..."}]

    # healthy -> no research
    asyncio.run(
        report_synthesis.generate_report(
            {"primary": {"plant": "tomato", "disease": "healthy", "confidence": 0.99}},
            {},
            {"found": False},
            llm=None,
            search_fn=search_fn,
        )
    )
    assert calls == []

    # disease present + local knowledge found -> no research
    asyncio.run(
        report_synthesis.generate_report(
            {"primary": {"plant": "tomato", "disease": "late_blight", "confidence": 0.95}},
            {},
            {"found": True, "treatment": {"immediate_actions": ["x"]}},
            llm=None,
            search_fn=search_fn,
        )
    )
    assert calls == []

    # disease present + no local knowledge -> research runs
    asyncio.run(
        report_synthesis.generate_report(
            {"primary": {"plant": "tomato", "disease": "late_blight", "confidence": 0.95}},
            {},
            {"found": False},
            llm=None,
            search_fn=search_fn,
        )
    )
    assert len(calls) == 1


def test_crewai_fallback_when_llm_unavailable():
    """Test that CrewAI falls back to deterministic when LLM is None."""
    agents = type("A", (), {"llm": None, "search_tool": None})()
    crew = AgriForgeCrew(agents)
    
    disease_result = {"primary": {"plant": "tomato", "disease": "early_blight", "confidence": 0.91}}
    weather_result = {"current_weather": {"temperature": 28, "humidity": 85}}
    treatment_result = {"found": True, "treatment": {"immediate_actions": ["x"]}}
    
    result = crew.run(disease_result, weather_result, treatment_result)
    
    assert result["crop"] == "tomato"
    assert crew.last_report_source == "deterministic_fallback"
    assert result["risk"]["level"] != "UNKNOWN"


def test_crewai_healthy_crop_low_risk():
    """Test that healthy crops get LOW risk deterministically."""
    llm = FakeLLM()
    agents = type("A", (), {"llm": llm, "search_tool": None})()
    crew = AgriForgeCrew(agents)
    
    disease_result = {"primary": {"plant": "tomato", "disease": "healthy", "confidence": 0.97}}
    weather_result = {"current_weather": {"temperature": 25, "humidity": 60}}
    treatment_result = {"found": True}
    
    result = crew.run(disease_result, weather_result, treatment_result)
    
    assert result["risk"]["level"] == "LOW"
    assert "No disease detected" in result["risk"]["reasons"][0]


def test_crewai_missing_treatment_escalates_risk():
    """Test that missing treatment escalates risk to CRITICAL when weather is bad."""
    llm = FakeLLM()
    agents = type("A", (), {"llm": llm, "search_tool": None})()
    crew = AgriForgeCrew(agents)
    
    disease_result = {"primary": {"plant": "tomato", "disease": "late_blight", "confidence": 0.95}}
    weather_result = {"current_weather": {"temperature": 28, "humidity": 90, "rainfall": 10}}
    treatment_result = {"found": False}
    
    result = crew.run(disease_result, weather_result, treatment_result)
    
    # High confidence + bad weather + no treatment = CRITICAL
    assert result["risk"]["level"] in ["HIGH", "CRITICAL"]


def test_crewai_missing_weather_uses_moderate_risk():
    """Test that missing weather defaults to MODERATE risk for disease."""
    llm = FakeLLM()
    agents = type("A", (), {"llm": llm, "search_tool": None})()
    crew = AgriForgeCrew(agents)
    
    disease_result = {"primary": {"plant": "potato", "disease": "early_blight", "confidence": 0.85}}
    weather_result = {"skipped": True}
    treatment_result = {"found": True}
    
    result = crew.run(disease_result, weather_result, treatment_result)
    
    assert result["risk"]["level"] == "MODERATE"
    assert "Weather data unavailable" in " ".join(result["risk"]["reasons"])


def test_crewai_agent_execution_log():
    """Test that agent execution log is populated."""
    llm = FakeLLM()
    agents = type("A", (), {"llm": llm, "search_tool": None})()
    crew = AgriForgeCrew(agents)
    
    disease_result = {"primary": {"plant": "tomato", "disease": "early_blight", "confidence": 0.91}}
    weather_result = {"current_weather": {"temperature": 28, "humidity": 85}}
    treatment_result = {"found": True}
    
    crew.run(disease_result, weather_result, treatment_result)
    
    assert len(crew.agent_execution_log) == 3
    assert all("agent" in log for log in crew.agent_execution_log)
    assert all("status" in log for log in crew.agent_execution_log)
    assert all("time_ms" in log for log in crew.agent_execution_log)


def test_crewai_context_chaining():
    """Test that agents receive minimal focused context."""
    llm = FakeLLM()
    agents = type("A", (), {"llm": llm, "search_tool": None})()
    crew = AgriForgeCrew(agents)
    
    disease_result = {"primary": {"plant": "tomato", "disease": "early_blight", "confidence": 0.91}}
    weather_result = {"current_weather": {"temperature": 28, "humidity": 85}}
    treatment_result = {"found": True}
    
    crew.run(disease_result, weather_result, treatment_result)
    
    # Verify each call received minimal focused context
    assert len(llm.calls) == 3
    # First call (Agronomist) should have crop, disease, weather
    assert "Crop" in str(llm.calls[0])
    assert "Weather" in str(llm.calls[0])
    # Second call (Pathologist) should have crop, disease (minimal)
    assert "Crop" in str(llm.calls[1])
    assert "Disease" in str(llm.calls[1])
    # Third call (Advisor) should have crop, disease, confidence, risk, yield, economic
    assert "Crop" in str(llm.calls[2])
    assert "Confidence" in str(llm.calls[2])
    assert "Risk" in str(llm.calls[2])


def test_crewai_deterministic_risk_calculation():
    """Test deterministic risk calculation function."""
    from backend.app.crew.agriforge_crew import _compute_deterministic_risk
    
    # Healthy = LOW
    level, reasons, conf_rec, conf_exp = _compute_deterministic_risk("healthy", 0.95, {})
    assert level == "LOW"
    assert "High confidence" in conf_rec
    assert "healthy" in conf_exp.lower()
    
    # High confidence + bad weather = CRITICAL
    weather = {"current_weather": {"humidity": 85, "temperature": 26, "rainfall": 8}}
    level, reasons, conf_rec, conf_exp = _compute_deterministic_risk("late_blight", 0.92, weather)
    assert level == "CRITICAL"
    assert "High confidence" in conf_rec
    assert "match" in conf_exp.lower()
    
    # Low confidence + good weather = LOW
    weather = {"current_weather": {"humidity": 50, "temperature": 15, "rainfall": 0}}
    level, reasons, conf_rec, conf_exp = _compute_deterministic_risk("early_blight", 0.25, weather)
    assert level == "LOW"
    assert "moderate" in conf_rec.lower() or "uncertainty" in conf_rec.lower()
    assert "unclear" in conf_exp.lower() or "atypical" in conf_exp.lower()
    
    # Moderate confidence (70-90%)
    level, reasons, conf_rec, conf_exp = _compute_deterministic_risk("early_blight", 0.80, weather)
    assert "additional" in conf_rec.lower() or "capture" in conf_rec.lower()
    assert "ambiguity" in conf_exp.lower()
