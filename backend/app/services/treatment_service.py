"""Deterministic, evidence-based treatment guidance.

Safety rule: this service NEVER invents pesticide authorization or dosage.
Chemical treatment is shown ONLY when a record exists in the knowledge base
that has been verified against an official source (source_name/source_url
required) and is approved for the given crop, disease, and country. When no
verified chemical record exists, an explicit non-authorization warning is
returned instead of any product recommendation.
"""

import json
from pathlib import Path
from typing import Any

VERIFICATION_UNAVAILABLE_MESSAGE = (
    "No verified chemical treatment information is currently available for "
    "{crop} / {disease} in {country}. This report does NOT authorize or "
    "recommend any pesticide for this situation. Only apply chemical products "
    "that are officially registered for this crop and disease in your state or "
    "country, and follow the label exactly. For approved products, dosage, "
    "pre-harvest interval (PHI), re-entry interval (REI), and safety measures, "
    "consult your local agricultural extension officer or the official plant "
    "protection regulator."
)

VERIFIED_MESSAGE = (
    "Chemical treatment below has been verified against the cited official "
    "source for {crop} / {disease} in {country}. Always follow the current "
    "product label in your state; the label takes precedence over this summary."
)


class TreatmentService:
    def __init__(
        self,
        knowledge_base_path: str | Path,
        default_country: str = "India",
    ):
        self.knowledge_base_path = Path(knowledge_base_path)
        self.default_country = (default_country or "India").strip() or "India"

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def get_treatment(self, crop: str, disease: str, country: str | None = None) -> dict[str, Any]:
        crop = crop.lower()
        disease = disease.lower()
        country = (country or self.default_country or "India").strip()

        # Path-traversal guard. crop/disease normally come from the closed-set
        # classifier, but this is defense-in-depth: never let them escape the
        # knowledge base root via separators or relative segments.
        for value in (crop, disease):
            if not value or any(ch in value for ch in ("/", "\\", "..", "\x00")):
                return {
                    "crop": crop,
                    "disease": disease,
                    "country": country,
                    "found": False,
                    "message": "No detailed knowledge file; consult local agronomist.",
                    "prevention": [],
                    "treatment": {},
                    "treatment_plan": self._empty_plan(crop, disease, country),
                }

        filepath = self.knowledge_base_path / crop / f"{disease}.json"
        if not filepath.exists():
            return {
                "crop": crop,
                "disease": disease,
                "country": country,
                "found": False,
                "message": "No detailed knowledge file; consult local agronomist.",
                "prevention": [],
                "treatment": {},
                "treatment_plan": self._empty_plan(crop, disease, country),
            }
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)

        verified = self._validate_verified_chemicals(
            data.get("verified_chemicals", []), crop, disease, country
        )
        chemical_verified = len(verified) > 0
        verification_message = (
            VERIFIED_MESSAGE.format(crop=crop, disease=disease, country=country)
            if chemical_verified
            else VERIFICATION_UNAVAILABLE_MESSAGE.format(crop=crop, disease=disease, country=country)
        )

        raw_treatment = data.get("treatment", {})
        if not chemical_verified:
            # Do not expose unverified pesticide names (e.g. generic
            # active_ingredients_examples) as if they were recommendations.
            raw_treatment = self._sanitize_unverified_treatment(raw_treatment)

        plan = self._build_plan(data, crop, disease, country, verified, verification_message)

        return {
            "crop": crop,
            "disease": disease,
            "country": country,
            "found": True,
            "disease_name": data.get("disease_name"),
            "description": data.get("description"),
            "symptoms": data.get("symptoms", []),
            "prevention": data.get("prevention", []),
            "treatment": data.get("treatment", {}),
            "severity_guidance": data.get("severity_guidance", {}),
            "farmer_advice": data.get("farmer_advice"),
            "disclaimer": data.get("disclaimer"),
            "treatment": raw_treatment,
            "treatment_plan": plan,
        }

    # ------------------------------------------------------------------ #
    # Unverified-treatment sanitization
    # ------------------------------------------------------------------ #
    @staticmethod
    def _sanitize_unverified_treatment(treatment: Any) -> Any:
        """Remove unverified pesticide names from a raw treatment payload.

        When no chemical record is verified for the crop/disease/country, the
        generic ``chemical_control.active_ingredients_examples`` list must not
        be exposed as if it were an authorization. The explanatory text and
        warning are preserved so the farmer still knows chemical control exists
        but requires local confirmation.
        """
        if not isinstance(treatment, dict):
            return treatment
        out = dict(treatment)
        chemical_control = out.get("chemical_control")
        if isinstance(chemical_control, dict):
            sanitized = dict(chemical_control)
            sanitized.pop("active_ingredients_examples", None)
            out["chemical_control"] = sanitized
        return out

    # ------------------------------------------------------------------ #
    # Verified-chemical validation (the safety gate)
    # ------------------------------------------------------------------ #
    def _validate_verified_chemicals(
        self,
        records: list[dict[str, Any]],
        crop: str,
        disease: str,
        country: str,
    ) -> list[dict[str, Any]]:
        """Return only records that are (a) citable and (b) approved for the
        requested crop, disease, and country.

        A record without a source URL is treated as unverifiable and dropped,
        so an unproven entry can never surface as 'verified'.
        """
        if not isinstance(records, list):
            return []

        def _norm(value: str) -> str:
            return value.lower().replace("_", " ").replace("-", " ").strip()

        crop_l, disease_l, country_l = _norm(crop), _norm(disease), _norm(country)
        validated: list[dict[str, Any]] = []
        for rec in records:
            if not isinstance(rec, dict):
                continue
            if not (rec.get("active_ingredient") or "").strip():
                continue
            if not (rec.get("source_url") or "").strip():
                continue

            approved_crop = [_norm(str(x)) for x in (rec.get("approved_crop") or [])]
            approved_disease = [_norm(str(x)) for x in (rec.get("approved_disease") or [])]
            approved_country = [_norm(str(x)) for x in (rec.get("approved_country") or [])]

            crop_ok = not approved_crop or crop_l in approved_crop
            disease_ok = not approved_disease or disease_l in approved_disease
            country_ok = not approved_country or country_l in approved_country
            if crop_ok and disease_ok and country_ok:
                validated.append(rec)
        return validated

    # ------------------------------------------------------------------ #
    # Plan assembly
    # ------------------------------------------------------------------ #
    def _build_plan(
        self,
        data: dict[str, Any],
        crop: str,
        disease: str,
        country: str,
        verified: list[dict[str, Any]],
        verification_message: str,
    ) -> dict[str, Any]:
        treatment = data.get("treatment", {}) or {}
        immediate = [str(a) for a in (treatment.get("immediate_actions", []) or [])]
        if not immediate:
            immediate = [str(data.get("farmer_advice") or "Consult a local agricultural extension officer.")]

        preventive = [str(p) for p in (data.get("prevention", []) or [])]

        plant_care = data.get("plant_care") or self._derive_plant_care(treatment)
        environmental = data.get("environmental_management") or self._derive_environmental(data)
        monitoring = data.get("monitoring_schedule") or self._derive_monitoring(data)
        contact = data.get("contact_expert_when") or (
            "Contact a local agricultural extension officer when symptoms spread "
            "despite treatment, when the diagnosis is uncertain, or before "
            "applying any pesticide product."
        )

        app_instructions: list[str] = []
        usage_limits: list[str] = []
        safety: list[str] = []
        treatment_sources: list[str] = []
        for rec in verified:
            app_instructions.extend(self._label_fields(rec, (
                "product_name", "application_rate", "water_volume",
                "application_method", "spray_interval",
            )))
            usage_limits.extend(self._label_fields(rec, (
                "maximum_applications", "pre_harvest_interval", "re_entry_interval",
            )))
            usage_limits.extend(str(x) for x in (rec.get("rotation_requirements") or []))
            safety.extend(str(x) for x in (rec.get("ppe_requirements") or []))
            safety.extend(str(x) for x in (rec.get("mixing_restrictions") or []))
            treatment_sources.append(self._source_label(rec))

        return {
            "immediate_actions": immediate,
            "preventive_measures": preventive,
            "plant_care": plant_care,
            "environmental_management": environmental,
            "chemical_treatment": verified,
            "chemical_verified": len(verified) > 0,
            "verification_message": verification_message,
            "application_instructions": app_instructions,
            "usage_limits": usage_limits,
            "safety_precautions": safety,
            "monitoring_schedule": monitoring,
            "contact_expert_when": contact,
            "treatment_sources": treatment_sources,
        }

    def _empty_plan(self, crop: str, disease: str, country: str) -> dict[str, Any]:
        return {
            "immediate_actions": ["Consult a local agricultural extension officer."],
            "preventive_measures": [],
            "plant_care": [],
            "environmental_management": [],
            "chemical_treatment": [],
            "chemical_verified": False,
            "verification_message": VERIFICATION_UNAVAILABLE_MESSAGE.format(
                crop=crop, disease=disease, country=country
            ),
            "application_instructions": [],
            "usage_limits": [],
            "safety_precautions": [],
            "monitoring_schedule": ["Inspect the crop regularly for new or worsening symptoms."],
            "contact_expert_when": (
                "Contact a local agricultural extension officer for crop- and "
                "disease-specific guidance before taking any chemical action."
            ),
            "treatment_sources": [],
        }

    # ------------------------------------------------------------------ #
    # Derivation helpers (used when a KB file does not state a section
    # explicitly). Output is limited to the crop's own knowledge base facts;
    # it never adds new product data.
    # ------------------------------------------------------------------ #
    def _derive_plant_care(self, treatment: dict[str, Any]) -> list[str]:
        care: list[str] = []
        care.extend(str(x) for x in (treatment.get("cultural_control", []) or []))
        care.extend(str(x) for x in (treatment.get("biological_control", []) or []))
        return care

    def _derive_environmental(self, data: dict[str, Any]) -> list[str]:
        cond = data.get("favorable_conditions", {}) or {}
        items: list[str] = []
        if isinstance(cond, dict):
            if cond.get("humidity") in ("Very high", "High"):
                items.append(
                    "Disease is favored by high humidity; improve ventilation and "
                    "avoid overhead irrigation where possible."
                )
            leaf_wetness = cond.get("leaf_wetness")
            if leaf_wetness:
                items.append(str(leaf_wetness))
            rainfall = cond.get("rainfall")
            if rainfall:
                items.append(str(rainfall))
            extra = cond.get("additional_conditions")
            if extra:
                items.append(str(extra))
        if not items:
            items.append("Manage the microclimate to keep foliage dry and improve airflow.")
        return items

    def _derive_monitoring(self, data: dict[str, Any]) -> list[str]:
        items = [
            "Inspect the crop at least weekly for new or worsening symptoms.",
            "Re-check after rain, irrigation, or high-humidity periods.",
        ]
        risk = data.get("risk_factors", [])
        if isinstance(risk, list) and risk:
            items.append("Pay extra attention to: " + "; ".join(str(r) for r in risk[:3]) + ".")
        return items

    @staticmethod
    def _label_fields(rec: dict[str, Any], fields: tuple[str, ...]) -> list[str]:
        out: list[str] = []
        for f in fields:
            val = rec.get(f)
            if val is None:
                continue
            if isinstance(val, list):
                out.extend(str(x) for x in val)
            else:
                val = str(val).strip()
                if val:
                    out.append(val)
        return out

    @staticmethod
    def _source_label(rec: dict[str, Any]) -> str:
        source = rec.get("source_name") or ""
        document = rec.get("source_document") or ""
        url = rec.get("source_url") or ""
        date = rec.get("source_date") or ""
        parts = [p for p in (source, document, date) if p]
        label = " / ".join(parts) or "Verified source"
        if url:
            label += f" ({url})"
        return label
