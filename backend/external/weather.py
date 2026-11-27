"""Open-Meteo archive and forecast weather clients cached in external_cache."""

from datetime import date, datetime, timezone
import json
from zoneinfo import ZoneInfo
import requests

from backend.db import SessionLocal
from backend.models import ExternalCache

OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


def _parse_daily_weather(daily: dict) -> dict[str, dict]:
    dates = daily.get("time") or []
    temps = daily.get("temperature_2m_max") or []
    precips = daily.get("precipitation_sum") or []
    out: dict[str, dict] = {}
    for idx, d_str in enumerate(dates):
        t_val = temps[idx] if idx < len(temps) and temps[idx] is not None else 30.0
        p_val = precips[idx] if idx < len(precips) and precips[idx] is not None else 0.0
        t_f = round(float(t_val), 2)
        p_f = round(float(p_val), 2)
        out[d_str] = {
            "temp_max": t_f,
            "precipitation": p_f,
            "heavy_rain": p_f > 10.0,
        }
    return out


def get_archive_weather(
    lat: float,
    lon: float,
    start_date: date,
    end_date: date,
    tz_name: str = "Asia/Kolkata",
    db=None,
) -> dict[str, dict]:
    """Fetch historical daily weather from Open-Meteo archive API and cache in external_cache."""
    cache_key = (
        f"weather_archive:{lat:.4f}:{lon:.4f}:{start_date.isoformat()}:{end_date.isoformat()}:{tz_name}"
    )
    own_session = db is None
    session = db if db is not None else SessionLocal()
    try:
        cached = session.query(ExternalCache).filter(ExternalCache.key == cache_key).first()
        if cached:
            return json.loads(cached.payload_json)

        params = {
            "latitude": lat,
            "longitude": lon,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "daily": "temperature_2m_max,precipitation_sum",
            "timezone": tz_name,
        }
        try:
            resp = requests.get(OPEN_METEO_ARCHIVE_URL, params=params, timeout=20)
            resp.raise_for_status()
            parsed = _parse_daily_weather(resp.json().get("daily") or {})
        except Exception:
            return {}

        if parsed:
            session.merge(
                ExternalCache(
                    key=cache_key,
                    payload_json=json.dumps(parsed),
                    fetched_at=datetime.now(timezone.utc),
                )
            )
            session.commit()
        return parsed
    finally:
        if own_session:
            session.close()


def get_forecast_weather(
    lat: float,
    lon: float,
    tz_name: str = "Asia/Kolkata",
    forecast_days: int = 7,
    db=None,
) -> dict[str, dict]:
    """Fetch 7-day daily weather forecast from Open-Meteo forecast API and cache in external_cache."""
    try:
        today_local = datetime.now(ZoneInfo(tz_name)).date()
    except Exception:
        today_local = datetime.now(timezone.utc).date()

    cache_key = f"weather_forecast:{lat:.4f}:{lon:.4f}:{today_local.isoformat()}:{forecast_days}:{tz_name}"
    own_session = db is None
    session = db if db is not None else SessionLocal()
    try:
        cached = session.query(ExternalCache).filter(ExternalCache.key == cache_key).first()
        if cached:
            return json.loads(cached.payload_json)

        params = {
            "latitude": lat,
            "longitude": lon,
            "daily": "temperature_2m_max,precipitation_sum",
            "forecast_days": forecast_days,
            "timezone": tz_name,
        }
        try:
            resp = requests.get(OPEN_METEO_FORECAST_URL, params=params, timeout=15)
            resp.raise_for_status()
            parsed = _parse_daily_weather(resp.json().get("daily") or {})
        except Exception:
            return {}

        if parsed:
            session.merge(
                ExternalCache(
                    key=cache_key,
                    payload_json=json.dumps(parsed),
                    fetched_at=datetime.now(timezone.utc),
                )
            )
            session.commit()
        return parsed
    finally:
        if own_session:
            session.close()


def get_weather_for_date(
    lat: float,
    lon: float,
    target_date: date,
    tz_name: str = "Asia/Kolkata",
    db=None,
) -> dict:
    """Return weather dict {temp_max, precipitation, heavy_rain} for archive or forecast date."""
    try:
        today_local = datetime.now(ZoneInfo(tz_name)).date()
    except Exception:
        today_local = datetime.now(timezone.utc).date()

    key_str = target_date.isoformat()
    if target_date < today_local:
        data = get_archive_weather(lat, lon, target_date, target_date, tz_name=tz_name, db=db)
        if key_str in data:
            return data[key_str]
    else:
        data = get_forecast_weather(lat, lon, tz_name=tz_name, forecast_days=7, db=db)
        if key_str in data:
            return data[key_str]

    return {"temp_max": None, "precipitation": None, "heavy_rain": False}
