"""Geocode free-text delivery addresses via Nominatim (OpenStreetMap).

No API key required. The usage policy (1 request/second, identifying
User-Agent) is respected, and results are cached on the Order row so each
address is looked up at most once. Any failure returns None — the tracking
map then simply shows the kitchen with a "location pending" note.
"""
import json
import logging
import sys
import time
import urllib.parse
import urllib.request

from django.conf import settings

logger = logging.getLogger(__name__)

# Balaju, Kathmandu — the single central kitchen every order leaves from.
KITCHEN_LAT = 27.7360
KITCHEN_LON = 85.3025

_last_request_at = 0.0


def geocoding_enabled() -> bool:
    """Never touch the network from the test runner; configurable via settings."""
    if "test" in sys.argv:
        return False
    return getattr(settings, "PAKWAN_GEOCODING", True)


def geocode_address(address: str):
    """Return (lat, lon) for a free-text address, or None on any failure."""
    global _last_request_at

    if not address or not address.strip():
        return None
    if not geocoding_enabled():
        return None

    # Nominatim usage policy: at most one request per second. Skipping here
    # just means the next tracking page view performs the lookup instead.
    if time.monotonic() - _last_request_at < 1.0:
        return None
    _last_request_at = time.monotonic()

    query = urllib.parse.urlencode(
        {
            "q": address if "nepal" in address.lower() else f"{address}, Nepal",
            "format": "json",
            "limit": 1,
            "countrycodes": "np",
        }
    )
    url = f"https://nominatim.openstreetmap.org/search?{query}"
    try:
        request = urllib.request.Request(
            url, headers={"User-Agent": "PakwanDemo/1.0 (hello@pakwan.com.np)"}
        )
        with urllib.request.urlopen(request, timeout=4) as response:
            data = json.loads(response.read().decode("utf-8"))
        if data:
            return float(data[0]["lat"]), float(data[0]["lon"])
    except Exception:
        logger.info("Geocoding failed for %r", address)
    return None
