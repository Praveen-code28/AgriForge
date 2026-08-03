import sys
from pathlib import Path
from backend.app.ml.disease_inference import DiseaseInferenceService
from backend.app.core.config import get_settings

settings = get_settings()
print("MODEL_PATH:", settings.MODEL_PATH)
print("Resolved MODEL_PATH:", Path(settings.MODEL_PATH).resolve())
print("Exists:", Path(settings.MODEL_PATH).exists())

try:
    service = DiseaseInferenceService(settings.MODEL_PATH)
    print("Predictor loaded:", service.predictor is not None)
except Exception as e:
    import traceback
    traceback.print_exc()
