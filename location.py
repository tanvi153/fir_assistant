"""
app/services/location.py
------------------------
Finds the nearest police station using Google Maps Places API.
Accepts latitude/longitude from WhatsApp location share.
"""

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()

PLACES_NEARBY_URL = "https://maps.googleapis.com/maps/api/place/nearbysearch/json"
PLACE_DETAILS_URL = "https://maps.googleapis.com/maps/api/place/details/json"


async def find_nearest_police_station(
    latitude: float, longitude: float
) -> dict | None:
    """
    Query Google Maps Places API for the nearest police station.

    Returns:
        dict with keys: name, address, phone, distance_text
        or None if not found / API unavailable.
    """
    if not settings.google_maps_api_key or settings.google_maps_api_key == "placeholder":
        logger.warning("Google Maps API key not configured — skipping location lookup")
        return None

    params = {
        "location": f"{latitude},{longitude}",
        "radius": 5000,               # 5 km radius
        "type": "police",
        "key": settings.google_maps_api_key,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(PLACES_NEARBY_URL, params=params)
            response.raise_for_status()
            data = response.json()

        results = data.get("results", [])
        if not results:
            logger.info("No police stations found within 5 km of %s, %s", latitude, longitude)
            return None

        # Take the first (closest) result
        station = results[0]
        place_id = station.get("place_id")
        name = station.get("name", "Unknown Police Station")
        vicinity = station.get("vicinity", "")

        # Fetch phone number via Place Details
        phone = await _get_place_phone(place_id) if place_id else None

        logger.info("Nearest police station: %s at %s", name, vicinity)
        return {
            "name": name,
            "address": vicinity,
            "phone": phone,
            "place_id": place_id,
        }

    except httpx.HTTPError as e:
        logger.error("Google Maps API HTTP error: %s", e)
        return None
    except Exception as e:
        logger.error("Location lookup failed: %s", e)
        return None


async def _get_place_phone(place_id: str) -> str | None:
    """Fetch formatted phone number from Place Details API."""
    params = {
        "place_id": place_id,
        "fields": "formatted_phone_number",
        "key": settings.google_maps_api_key,
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(PLACE_DETAILS_URL, params=params)
        resp.raise_for_status()
        result = resp.json().get("result", {})
    return result.get("formatted_phone_number")
