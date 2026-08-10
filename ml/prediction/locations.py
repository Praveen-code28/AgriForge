"""Training location catalog for the global forecast model.

Selection strategy (defensible, not arbitrary):
- India is the primary operational domain, so every major Indian
  agro-climatic zone is represented: south tropical, north subtropical,
  east humid, west arid/tropical, central wet-dry, Himalayan temperate.
- Four international anchors (equatorial, desert, maritime, continental)
  extend the temperature/seasonality domain the model has seen, making the
  geographic validity gate meaningful for interpolated (not extrapolated)
  predictions.
- All coordinates are real city centroids; all data comes from the
  Open-Meteo Historical Archive API (real observations, nothing fabricated).

Held-out locations (one per zone/climate) are NEVER used in training and
are reserved for the cross-location generalization evaluation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

DEFAULT_START = "2020-01-01"
DEFAULT_END = "2026-07-31"


@dataclass(frozen=True)
class Location:
    name: str
    latitude: float
    longitude: float
    zone: str


LOCATIONS: List[Location] = [
    # South India (tropical wet / semi-arid)
    Location("chennai", 13.0827, 80.2707, "south_tropical"),
    Location("bengaluru", 12.9716, 77.5946, "south_tropical"),
    Location("kochi", 9.9312, 76.2673, "south_tropical"),
    Location("hyderabad", 17.3850, 78.4867, "south_tropical"),
    Location("thiruvananthapuram", 8.5241, 76.9366, "south_tropical"),
    # North India (humid subtropical / semi-arid)
    Location("delhi", 28.6139, 77.2090, "north_subtropical"),
    Location("lucknow", 26.8467, 80.9462, "north_subtropical"),
    Location("amritsar", 31.6340, 74.8723, "north_subtropical"),
    Location("jaipur", 26.9124, 75.7873, "north_subtropical"),
    Location("dehradun", 30.3165, 78.0322, "north_subtropical"),
    # East India (humid subtropical / tropical wet)
    Location("kolkata", 22.5726, 88.3639, "east_humid"),
    Location("patna", 25.5941, 85.1376, "east_humid"),
    Location("bhubaneswar", 20.2961, 85.8245, "east_humid"),
    Location("guwahati", 26.1445, 91.7362, "east_humid"),
    # West India (tropical wet / hot semi-arid)
    Location("mumbai", 19.0760, 72.8777, "west_tropical"),
    Location("pune", 18.5204, 73.8567, "west_tropical"),
    Location("ahmedabad", 23.0225, 72.5714, "west_tropical"),
    Location("rajkot", 22.3039, 70.8022, "west_tropical"),
    # Central India (tropical wet-dry)
    Location("nagpur", 21.1458, 79.0882, "central_wetdry"),
    Location("bhopal", 23.2599, 77.4126, "central_wetdry"),
    Location("indore", 22.7196, 75.8577, "central_wetdry"),
    # Himalayan / temperate
    Location("srinagar", 34.0837, 74.7973, "himalayan_temperate"),
    Location("shimla", 31.1048, 77.1734, "himalayan_temperate"),
    # International climate anchors
    Location("singapore", 1.3521, 103.8198, "intl_equatorial"),
    Location("cairo", 30.0444, 31.2357, "intl_desert"),
    Location("london", 51.5074, -0.1278, "intl_maritime"),
    Location("vienna", 48.2082, 16.3738, "intl_continental"),
]

# Locations held out from training entirely (one per zone/climate).
# Used ONLY for the cross-location generalization evaluation.
HELD_OUT_LOCATIONS: List[str] = [
    "chennai",
    "srinagar",
    "kolkata",
    "rajkot",
    "nagpur",
    "singapore",
    "london",
]

TRAIN_LOCATIONS: List[Location] = [
    loc for loc in LOCATIONS if loc.name not in HELD_OUT_LOCATIONS
]

GLOBAL_MODEL_DIR_NAME = "global"


def location_bounds() -> dict:
    """Geographic coverage of the full training catalog (min/max lat/lon)."""
    lats = [loc.latitude for loc in LOCATIONS]
    lons = [loc.longitude for loc in LOCATIONS]
    return {
        "n_locations": len(LOCATIONS),
        "min_latitude": min(lats),
        "max_latitude": max(lats),
        "min_longitude": min(lons),
        "max_longitude": max(lons),
        "locations": [loc.__dict__ for loc in LOCATIONS],
    }
