"""Tests for the evidence-based treatment plan and the no-hallucination
chemical safety rule.

Covers the 7 required scenarios:
 1. potato late blight  2. potato early blight  3. tomato leaf mold
 4. tomato early blight  5. healthy potato       6. healthy tomato
 7. LLM can never override or invent chemical treatment data.
"""

import json

import pytest

from backend.app.crew.agriforge_crew import AgriForgeCrew
from backend.app.services import report_synthesis
from backend.app.services.treatment_service import (
    TreatmentService,
    VERIFICATION_UNAVAILABLE_MESSAGE,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
VERIFIED_RECORD = {
    "active_ingredient": "Dummy Fungicide A",
    "product_name": "DummyFlow 75",
    "registration_status": "Registered",
    "approved_country": ["India"],
    "approved_crop": ["potato"],
    "approved_disease": ["late blight"],
    "application_rate": "2.0 kg/ha",
    "water_volume": "500 L/ha",
    "application_method": "Foliar spray",
    "spray_interval": "7 days",
    "maximum_applications": "4 per season",
    "pre_harvest_interval": "14 days",
    "re_entry_interval": "24 hours",
    "ppe_requirements": ["Chemical-resistant gloves", "Goggles"],
    "mixing_restrictions": ["Do not mix with lime-based products"],
    "rotation_requirements": ["Alternate with a different mode-of-action group"],
    "source_name": "Fixture Regulatory Authority",
    "source_document": "Fixture Label #123",
    "source_url": "https://example.gov.in/verify/123",
    "source_date": "2024-01-01",
    "verification_date": "2026-01-01",
}

MINIMAL_KB = {
    "disease_id": "potato_late_blight",
    "crop": "Potato",
    "disease_name": "Late Blight",
    "description": "A destructive disease.",
    "prevention": ["Use certified seed"],
    "treatment": {
        "immediate_actions": ["Inspect the crop"],
        "cultural_control": ["Improve airflow"],
        "biological_control": ["Consider registered biologicals"],
    },
    "favorable_conditions": {"humidity": "Very high", "leaf_wetness": "Prolonged wetness favours disease"},
    "farmer_advice": "Inspect frequently.",
}


def _write_kb(tmp_path, records, extra=None):
    data = dict(MINIMAL_KB)
    if extra:
        data.update(extra)
    data["verified_chemicals"] = records
    (tmp_path / "potato").mkdir(parents=True, exist_ok=True)
    (tmp_path / "potato" / "late_blight.json").write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8"
    )
    return tmp_path


def _plan(result):
    return result["treatment_plan"]


def _report_for(result, disease="late_blight", plant="potato"):
    disease_result = {"primary": {"plant": plant, "disease": disease, "confidence": 0.95}}
    return report_synthesis.build_deterministic_report(disease_result, {}, result)


# ---------------------------------------------------------------------------
# Case 1-4: real KB diseases are NOT chemically verified (no invented data)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "crop,disease",
    [
        ("potato", "late_blight"),
        ("potato", "early_blight"),
        ("tomato", "leaf_mold"),
        ("tomato", "early_blight"),
    ],
)
def test_real_kb_diseases_return_non_authorization_warning(tmp_path, crop, disease):
    service = TreatmentService(tmp_path, default_country="India")
    # Use the real repo KB.
    from backend.app.core.config import get_settings

    service = TreatmentService(get_settings().repo_root / get_settings().KNOWLEDGE_BASE_PATH)
    result = service.get_treatment(crop, disease, country="India")

    plan = _plan(result)
    assert plan["chemical_verified"] is False
    assert plan["chemical_treatment"] == []
    assert "does NOT authorize" in plan["verification_message"]
    # Non-chemical, evidence-based sections are present.
    assert plan["immediate_actions"]
    assert plan["plant_care"]
    assert plan["environmental_management"]
    assert plan["monitoring_schedule"]
    assert plan["contact_expert_when"]

    report = _report_for(result, disease=disease, plant=crop)
    assert report["treatment"]["chemical_verified"] is False
    assert report["treatment"]["verification_message"]
    assert report["treatment"]["plant_care"]
    assert "does NOT authorize" in report["treatment"]["verification_message"]


# ---------------------------------------------------------------------------
# Verified chemical path (fixture KB)
# ---------------------------------------------------------------------------
def test_verified_chemical_is_shown_with_source(tmp_path):
    service = TreatmentService(_write_kb(tmp_path, [VERIFIED_RECORD]), default_country="India")
    result = service.get_treatment("potato", "late_blight", country="India")

    plan = _plan(result)
    assert plan["chemical_verified"] is True
    assert len(plan["chemical_treatment"]) == 1
    rec = plan["chemical_treatment"][0]
    assert rec["active_ingredient"] == "Dummy Fungicide A"
    assert rec["source_url"].startswith("https://")
    assert "2.0 kg/ha" in plan["application_instructions"]
    assert "14 days" in plan["usage_limits"]
    assert "Chemical-resistant gloves" in plan["safety_precautions"]
    assert any("Fixture Regulatory Authority" in s for s in plan["treatment_sources"])

    report = _report_for(result)
    assert report["treatment"]["chemical_verified"] is True
    assert report["treatment"]["chemical_treatment"][0]["active_ingredient"] == "Dummy Fungicide A"
    # Source appears in the report citations.
    assert any("example.gov.in" in s["url"] for s in report["sources"])


def test_country_filter_excludes_non_approved_records(tmp_path):
    service = TreatmentService(_write_kb(tmp_path, [VERIFIED_RECORD]), default_country="India")
    # Not approved for Kenya -> treated as unverified.
    result = service.get_treatment("potato", "late_blight", country="Kenya")
    plan = _plan(result)
    assert plan["chemical_verified"] is False
    assert plan["chemical_treatment"] == []


def test_universal_record_approved_for_any_country(tmp_path):
    record = dict(VERIFIED_RECORD)
    record["approved_country"] = []
    service = TreatmentService(_write_kb(tmp_path, [record]), default_country="India")
    result = service.get_treatment("potato", "late_blight", country="Mexico")
    plan = _plan(result)
    assert plan["chemical_verified"] is True


def test_record_without_source_is_dropped(tmp_path):
    record = dict(VERIFIED_RECORD)
    record["source_url"] = ""
    service = TreatmentService(_write_kb(tmp_path, [record]), default_country="India")
    result = service.get_treatment("potato", "late_blight", country="India")
    plan = _plan(result)
    assert plan["chemical_verified"] is False
    assert plan["chemical_treatment"] == []


def test_wrong_crop_disease_not_approved(tmp_path):
    record = dict(VERIFIED_RECORD)
    record["approved_crop"] = ["tomato"]
    record["approved_disease"] = ["leaf mold"]
    service = TreatmentService(_write_kb(tmp_path, [record]), default_country="India")
    result = service.get_treatment("potato", "late_blight", country="India")
    assert _plan(result)["chemical_verified"] is False


# ---------------------------------------------------------------------------
# Case 5-6: healthy crops (no treatment, no pesticide)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("crop", ["potato", "tomato"])
def test_healthy_crop_has_no_chemical_treatment(tmp_path, crop):
    from backend.app.core.config import get_settings

    service = TreatmentService(get_settings().repo_root / get_settings().KNOWLEDGE_BASE_PATH)
    result = service.get_treatment(crop, "healthy", country="India")

    plan = _plan(result)
    assert plan["chemical_verified"] is False
    assert plan["chemical_treatment"] == []
    assert "No treatment required" in plan["immediate_actions"]
    assert plan["plant_care"]

    report = _report_for(result, disease="healthy", plant=crop)
    assert report["treatment"]["chemical_verified"] is False


# ---------------------------------------------------------------------------
# Report structure: all 12 sections always present
# ---------------------------------------------------------------------------
def test_report_treatment_has_all_twelve_sections(tmp_path):
    service = TreatmentService(_write_kb(tmp_path, [VERIFIED_RECORD]), default_country="India")
    result = service.get_treatment("potato", "late_blight", country="India")
    report = _report_for(result)
    t = report["treatment"]
    for key in (
        "immediate_actions",
        "preventive_measures",
        "plant_care",
        "environmental_management",
        "chemical_treatment",
        "chemical_verified",
        "verification_message",
        "application_instructions",
        "usage_limits",
        "safety_precautions",
        "monitoring_schedule",
        "contact_expert_when",
        "treatment_sources",
    ):
        assert key in t, f"missing treatment section: {key}"


def test_legacy_treatment_result_still_has_all_sections(tmp_path):
    # Old-style treatment result with no plan -> defaults, no crash.
    treatment_result = {"found": True, "treatment": {"immediate_actions": ["x"]}}
    report = _report_for(treatment_result)
    t = report["treatment"]
    assert t["chemical_verified"] is False
    assert t["chemical_treatment"] == []
    assert t["verification_message"] == ""
    assert t["plant_care"] == []


# ---------------------------------------------------------------------------
# Case 7: LLM can never override or invent chemical treatment data
# ---------------------------------------------------------------------------
class HallucinatingLLM:
    def __init__(self):
        self.calls = []

    def call(self, messages):
        self.calls.append(messages)
        if len(self.calls) == 1:
            return "Humid conditions favour disease."
        if len(self.calls) == 2:
            return "Late blight is caused by Phytophthora infestans."
        # Farmer advisor tries to inject fabricated pesticide data.
        return json.dumps({
            "treatment": {
                "immediate_actions": ["Fake action"],
                "chemical_treatment": [
                    {"active_ingredient": "Invented Poison X", "application_rate": "999 kg/ha"}
                ],
            },
            "chemical_verified": True,
            "farmer_summary": "Spray Invented Poison X immediately at 999 kg/ha.",
        })


def test_llm_cannot_override_verified_treatment_data(tmp_path):
    service = TreatmentService(_write_kb(tmp_path, [VERIFIED_RECORD]), default_country="India")
    treatment_result = service.get_treatment("potato", "late_blight", country="India")

    llm = HallucinatingLLM()
    agents = type("A", (), {"llm": llm, "search_tool": None})()
    crew = AgriForgeCrew(agents)

    disease_result = {"primary": {"plant": "potato", "disease": "late_blight", "confidence": 0.95}}
    result = crew.run(disease_result, {}, treatment_result)

    t = result["treatment"]
    # The LLM's fabricated chemical record must never appear.
    assert t["chemical_verified"] is True
    assert len(t["chemical_treatment"]) == 1
    assert t["chemical_treatment"][0]["active_ingredient"] == "Dummy Fungicide A"
    assert all("Invented Poison X" != c.get("active_ingredient") for c in t["chemical_treatment"])
    assert "does NOT authorize" not in t["verification_message"]


def test_llm_cannot_override_unverified_treatment_data(tmp_path):
    # Empty verified KB -> even if the LLM invents a product, it is ignored.
    service = TreatmentService(_write_kb(tmp_path, []), default_country="India")
    treatment_result = service.get_treatment("potato", "late_blight", country="India")

    llm = HallucinatingLLM()
    agents = type("A", (), {"llm": llm, "search_tool": None})()
    crew = AgriForgeCrew(agents)

    disease_result = {"primary": {"plant": "potato", "disease": "late_blight", "confidence": 0.95}}
    result = crew.run(disease_result, {}, treatment_result)

    t = result["treatment"]
    assert t["chemical_verified"] is False
    assert t["chemical_treatment"] == []
    assert "does NOT authorize" in t["verification_message"]


def test_llm_synthesis_prompt_forbids_pesticide_invention():
    assert "Never claim a pesticide is authorized" in report_synthesis._SYSTEM_PROMPT
    assert "verified_active_ingredients" in report_synthesis._SYSTEM_PROMPT
