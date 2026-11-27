"""Open-Meteo geocoding client with DB external_cache support."""

from datetime import datetime, timezone
import json
import requests

from backend.db import SessionLocal
from backend.models import ExternalCache

OPEN_METEO_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"


def geocode_city(city: str, country_code: str | None = None, db=None) -> list[dict]:
    """Return geocoded matches [{name, country_code, admin1, lat, lon, timezone}] cached in DB."""
    city_clean = (city or "").strip()
    if not city_clean:
        return []
    cc_norm = (country_code or "").strip().upper()
    cache_key = f"geocode:{city_clean.lower()}:{cc_norm}"

    own_session = db is None
    session = db if db is not None else SessionLocal()
    try:
        cached = session.query(ExternalCache).filter(ExternalCache.key == cache_key).first()
        if cached:
            return json.loads(cached.payload_json)

        params = {"name": city_clean, "count": 5, "language": "en", "format": "json"}
        try:
            resp = requests.get(OPEN_METEO_GEOCODE_URL, params=params, timeout=12)
            resp.raise_for_status()
            raw_results = resp.json().get("results") or []
        except Exception:
            return []

        formatted = []
        for item in raw_results:
            item_cc = (item.get("country_code") or "").upper()
            if cc_norm and item_cc != cc_norm:
                continue
            formatted.append(
                {
                    "name": item.get("name") or city_clean,
                    "country_code": item_cc or "IN",
                    "admin1": item.get("admin1") or "",
                    "lat": float(item["latitude"]),
                    "lon": float(item["longitude"]),
                    "timezone": item.get("timezone") or "UTC",
                }
            )

        if not formatted and cc_norm:
            for item in raw_results:
                formatted.append(
                    {
                        "name": item.get("name") or city_clean,
                        "country_code": (item.get("country_code") or "IN").upper(),
                        "admin1": item.get("admin1") or "",
                        "lat": float(item["latitude"]),
                        "lon": float(item["longitude"]),
                        "timezone": item.get("timezone") or "UTC",
                    }
                )

        if formatted:
            session.merge(
                ExternalCache(
                    key=cache_key,
                    payload_json=json.dumps(formatted),
                    fetched_at=datetime.now(timezone.utc),
                )
            )
            session.commit()
        return formatted
    finally:
        if own_session:
            session.close()
