"""Global multi-location weather forecasting ML package for AgriForge.

This is an ADDITIONAL intelligence layer on top of the existing
OpenWeather + rule-based weather pipeline. It predicts concrete future
weather variables (temperature, precipitation) at +1/+3/+7 days using a
single GLOBAL model trained on real historical weather from many
geographically diverse locations.

Design:
- One global model (per target x horizon), trained on pooled rows from
  many real locations. Latitude/longitude are input features so the model
  can generalize to arbitrary user locations within its geographic domain.
- Evaluation is location-aware: temporal split (future dates for known
  locations) AND held-out-location split (never-seen cities).
- A (target, horizon) model is kept ONLY if it beats the best baseline
  (persistence / climatology) on BOTH evaluation axes.
- Inference uses the user's actual lat/lon + recent real observations.
- A geographic validity gate refuses to predict for locations wildly
  outside the training domain (returns available=False, graceful fallback
  to the existing OpenWeather/rule-based pipeline).
"""

from .features import FEATURE_COLUMNS  # noqa: F401

__all__ = ["FEATURE_COLUMNS"]
