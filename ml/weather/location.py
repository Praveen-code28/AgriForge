from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Optional

import requests

logger = logging.getLogger(__name__)

# Open-Meteo's geocoding API is free and key-less, which keeps address-based
# weather lookups working without adding another credential to the setup.
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
GEOCODING_TIMEOUT_SECONDS = 8


@dataclass
class Location:
    lat: float
    lon: float
    district: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None


class LocationResolver:
    """Resolve a weather location from coordinates or a free-text address.

    Coordinates are used as-is. Addresses are geocoded with the free Open-Meteo
    geocoding API; if geocoding fails the resolver raises instead of fabricating
    coordinates, so the weather layer can report "unavailable" rather than show
    weather for the wrong place.
    """

    def __init__(self, geocoding_api_key: Optional[str] = None, timeout: int = GEOCODING_TIMEOUT_SECONDS):
        # The public Open-Meteo geocoding endpoint does not require a key.
        self.api_key = geocoding_api_key
        self.timeout = timeout

    def resolve(
        self,
        lat: Optional[float] = None,
        lon: Optional[float] = None,
        address: Optional[str] = None,
    ) -> Location:
        """Resolve location from GPS coordinates or an address."""
        if lat is not None and lon is not None:
            return self._from_coords(lat, lon)
        if address and address.strip():
            return self._from_address(address.strip())
        raise ValueError("Either coordinates or address must be provided")

    def _from_coords(self, lat: float, lon: float) -> Location:
        # The free endpoint used here is forward geocoding only. District/state
        # stay empty rather than being filled with placeholder names.
        return Location(lat=float(lat), lon=float(lon))

    def _from_address(self, address: str) -> Location:
        params: dict[str, Any] = {
            "name": address,
            "count": 1,
            "language": "en",
            "format": "json",
        }
        if self.api_key:
            params["apikey"] = self.api_key

        try:
            response = requests.get(GEOCODING_URL, params=params, timeout=self.timeout)
            response.raise_for_status()
            results = response.json().get("results") or []
        except (requests.RequestException, ValueError) as exc:
            logger.warning("Geocoding failed for address %r: %s", address, exc)
            raise ValueError("Unable to geocode the provided address.") from exc

        if not results:
            raise ValueError("Address could not be located. Provide latitude/longitude instead.")

        match = results[0]
        return Location(
            lat=float(match["latitude"]),
            lon=float(match["longitude"]),
            district=match.get("admin2") or match.get("name"),
            state=match.get("admin1"),
            country=match.get("country"),
        )
