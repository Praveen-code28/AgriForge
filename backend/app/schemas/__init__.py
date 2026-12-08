from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


# Strict allowlist for weather/disease queries. The model and the treatment
# knowledge base only support these crops/diseases; constraining inputs here
# prevents path traversal via ``crop``/``disease`` (see orchestrator path
# resolution) and rejects requests the system cannot answer.
ALLOWED_CROPS: frozenset[str] = frozenset({"potato", "tomato"})
ALLOWED_DISEASES_BY_CROP: dict[str, frozenset[str]] = {
    "potato": frozenset({"early_blight", "healthy", "late_blight"}),
    "tomato": frozenset({
        "bacterial_spot",
        "early_blight",
        "healthy",
        "late_blight",
        "leaf_mold",
        "mosaic_virus",
        "septoria_leaf_spot",
        "spider_mites",
        "target_spot",
        "yellow_leaf_curl_virus",
    }),
}


class UserBase(BaseModel):
    email: EmailStr
    full_name: str | None = None


class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def _password_fits_bcrypt(cls, value: str) -> str:
        # bcrypt only uses the first 72 bytes; a longer password would raise at
        # hash time and surface as a 500.
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must not exceed 72 bytes.")
        return value


class UserRead(UserBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    is_active: bool


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenPayload(BaseModel):
    sub: str | None = None


class FarmBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    location_lat: float | None = Field(default=None, ge=-90, le=90)
    location_lon: float | None = Field(default=None, ge=-180, le=180)
    address: str | None = Field(default=None, max_length=512)


class FarmCreate(FarmBase):
    pass


class FarmRead(FarmBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int


class PredictionCandidate(BaseModel):
    plant: str
    disease: str
    confidence: float
    remedy: str | None = None


class PredictionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    image_path: str
    primary_plant: str
    primary_disease: str
    primary_confidence: float
    predictions: list[PredictionCandidate]
    created_at: str


class PaginatedPredictions(BaseModel):
    items: list[PredictionRead]
    total: int
    page: int
    page_size: int


class WeatherAnalysisRequest(BaseModel):
    crop: str
    disease: str
    confidence: float = Field(ge=0, le=1)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    address: str | None = Field(default=None, max_length=512)

    @field_validator("crop", "disease")
    @classmethod
    def _normalize(cls, value: str) -> str:
        return value.strip().lower()

    @model_validator(mode="after")
    def _validate_crop_disease(self) -> "WeatherAnalysisRequest":
        if self.crop not in ALLOWED_CROPS:
            raise ValueError(
                f"Unsupported crop '{self.crop}'. Supported crops: {sorted(ALLOWED_CROPS)}."
            )
        allowed = ALLOWED_DISEASES_BY_CROP[self.crop]
        if self.disease not in allowed:
            raise ValueError(
                f"Unsupported disease '{self.disease}' for crop '{self.crop}'. "
                f"Supported diseases: {sorted(allowed)}."
            )
        return self


class CompleteAnalysisResponse(BaseModel):
    prediction_id: int
    disease: dict
    treatment: dict
    weather: dict | None
    combined: dict


class SupportedCropInfo(BaseModel):
    crop: str
    diseases: list[str]


class SupportedCropsResponse(BaseModel):
    crops: list[SupportedCropInfo]
    ood_limitation: str


from .ai_report import (
    AIReport,
    AIReportDisease,
    AIReportRisk,
    AIReportSource,
    AIReportTreatment,
    AIReportWeather,
)


class AIReportResponse(BaseModel):
    prediction_id: int
    disease: dict
    treatment: dict
    weather: dict | None
    combined: dict
    ai_report: AIReport | dict | None
    ai_report_source: str | None = None
    timings: dict | None = None
    agent_execution_log: list[dict] = Field(default_factory=list, description="Per-agent execution metrics and status.")
    request_id: str = Field(default="", description="Unique request identifier for tracing.")
    metrics: dict = Field(default_factory=dict, description="Request-level performance metrics.")


class YieldPredictionRequest(BaseModel):
    soil_ph: float = Field(ge=0, le=14)
    nitrogen: float = Field(ge=0, le=1000)
    phosphorus: float = Field(ge=0, le=1000)
    potassium: float = Field(ge=0, le=1000)
    crop: str = Field(min_length=1, max_length=64)


class YieldPredictionResponse(BaseModel):
    estimated_yield: float
    confidence: float
    risk_assessment: str
    comparisons: list[dict]


class ForecastRequest(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
