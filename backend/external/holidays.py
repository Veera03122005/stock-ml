"""Holiday client: Calendarific -> Python `holidays` package -> festivals_fallback.yaml."""

from datetime import date, datetime, timezone
import json
import os
import re
import holidays as pyholidays
import requests
import yaml

from backend.config import Config
from backend.db import SessionLocal
from backend.models import ExternalCache

CALENDARIFIC_URL = "https://calendarific.com/api/v2/holidays"

_PEAK_KEYWORDS = (
    "eid al-fitr",
    "id-ul-fitr",
    "ramzan",
    "bakrid",
    "eid al-adha",
    "eid-ul-zuha",
    "id-ul-zuha",
    "christmas",
    "new year",
    "diwali",
    "deepavali",
    "dussehra",
    "vijayadashami",
    "holi",
    "pongal",
    "makar sankranti",
    "onam",
    "baisakhi",
)

_DIP_KEYWORDS = (
    "shivaratri",
    "janmashtami",
    "ganesh",
    "good friday",
    "buddha",
    "mahavir",
    "guru nanak",
    "ram navami",
    "navratri",
    "shravan",
    "gandhi jayanti",
)

_BAKRID_KEYWORDS = ("bakrid", "eid al-adha", "eid-ul-zuha", "id-ul-zuha")

_TYPE_RANK = {"non_veg_peak": 3, "non_veg_dip": 2, "general": 1, "none": 0}


def _holiday_priority(entry: dict, primary_type: str = "") -> tuple[int, int]:
    type_rank = _TYPE_RANK.get(entry.get("type", "general"), 1)
    pt = (primary_type or "").lower()
    is_major = 1 if ("gazetted" in pt or "national" in pt) else 0
    return (type_rank, is_major)


def _has_keyword(low: str, keywords: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(k)}\b", low) for k in keywords)


def classify_holiday_type(name: str) -> tuple[str, bool]:
    """Classify holiday name into (non_veg_peak | non_veg_dip | general, is_bakrid)."""
    low = (name or "").strip().lower()
    if not low:
        return "none", False
    is_bakrid = _has_keyword(low, _BAKRID_KEYWORDS)
    if _has_keyword(low, _PEAK_KEYWORDS):
        return "non_veg_peak", is_bakrid
    if _has_keyword(low, _DIP_KEYWORDS):
        return "non_veg_dip", False
    return "general", False


def _load_fallback_yaml(country_code: str, year: int) -> dict[str, dict]:
    yaml_path = Config.CONFIG_DIR / "festivals_fallback.yaml"
    if not yaml_path.is_file():
        return {}
    raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
    rows = raw.get(country_code.upper()) or []
    out: dict[str, dict] = {}
    prefix = f"{year:04d}-"
    for row in rows:
        d_str = str(row.get("date") or "")
        if not d_str.startswith(prefix):
            continue
        name = str(row.get("name") or "Festival")
        h_type = str(row.get("type") or "")
        if h_type not in ("non_veg_peak", "non_veg_dip", "general"):
            h_type, is_bakrid = classify_holiday_type(name)
        else:
            _, is_bakrid_kw = classify_holiday_type(name)
            is_bakrid = bool(row.get("is_bakrid", is_bakrid_kw))
        out[d_str] = {
            "name": name,
            "type": h_type,
            "is_bakrid": is_bakrid,
            "verified": False,
            "source": "fallback_yaml",
        }
    return out


def get_holidays_for_year(
    country_code: str = "IN",
    year: int = 2026,
    db=None,
) -> dict[str, dict]:
    """Fetch holidays for (country_code, year) via Calendarific -> python holidays -> YAML fallback."""
    cc = (country_code or "IN").strip().upper()
    cache_key = f"holidays:{cc}:{year}"

    own_session = db is None
    session = db if db is not None else SessionLocal()
    try:
        cached = session.query(ExternalCache).filter(ExternalCache.key == cache_key).first()
        if cached:
            return json.loads(cached.payload_json)

        result: dict[str, dict] = {}
        api_key = os.getenv("CALENDARIFIC_API_KEY", "").strip()

        # 1. Calendarific API (if key configured)
        if api_key:
            try:
                resp = requests.get(
                    CALENDARIFIC_URL,
                    params={"api_key": api_key, "country": cc, "year": year},
                    timeout=15,
                )
                resp.raise_for_status()
                items = (resp.json().get("response") or {}).get("holidays") or []
                best_rank: dict[str, tuple[int, int]] = {}
                for item in items:
                    iso_dt = ((item.get("date") or {}).get("iso") or "")[:10]
                    if len(iso_dt) != 10:
                        continue
                    name = str(item.get("name") or "")
                    h_type, is_bakrid = classify_holiday_type(name)
                    candidate = {
                        "name": name,
                        "type": h_type,
                        "is_bakrid": is_bakrid,
                        "verified": True,
                        "source": "calendarific",
                    }
                    rank = _holiday_priority(candidate, str(item.get("primary_type") or ""))
                    if iso_dt not in result or rank > best_rank[iso_dt]:
                        result[iso_dt] = candidate
                        best_rank[iso_dt] = rank
            except Exception:
                result = {}

        # 2. Fallback: Python `holidays` package
        if not result:
            try:
                cal = pyholidays.country_holidays(cc, years=[year])
                for dt, name in sorted(cal.items()):
                    h_type, is_bakrid = classify_holiday_type(name)
                    result[dt.isoformat()] = {
                        "name": name,
                        "type": h_type,
                        "is_bakrid": is_bakrid,
                        "verified": True,
                        "source": "python_holidays",
                    }
            except Exception:
                result = {}

        # 3. Fallback: config/festivals_fallback.yaml (verified: false)
        if not result:
            result = _load_fallback_yaml(cc, year)

        session.merge(
            ExternalCache(
                key=cache_key,
                payload_json=json.dumps(result),
                fetched_at=datetime.now(timezone.utc),
            )
        )
        session.commit()
        return result
    finally:
        if own_session:
            session.close()


def get_holiday_context(
    target_date: date,
    country_code: str = "IN",
    db=None,
    holidays_map: dict[str, dict] | None = None,
) -> dict:
    """Return {is_holiday, name, type, is_bakrid, verified, days_to_next_holiday} for target_date."""
    if holidays_map is None:
        h_map = dict(get_holidays_for_year(country_code, target_date.year, db=db))
        if target_date.month == 12:
            h_map.update(get_holidays_for_year(country_code, target_date.year + 1, db=db))
    else:
        h_map = holidays_map

    key_str = target_date.isoformat()
    today_hol = h_map.get(key_str)

    days_to_next: int | None = None
    future_dates = sorted(
        date.fromisoformat(d) for d in h_map.keys() if date.fromisoformat(d) > target_date
    )
    if future_dates:
        days_to_next = (future_dates[0] - target_date).days

    if today_hol:
        return {
            "is_holiday": True,
            "name": today_hol["name"],
            "type": today_hol["type"],
            "is_bakrid": bool(today_hol.get("is_bakrid", False)),
            "verified": bool(today_hol.get("verified", True)),
            "days_to_next_holiday": days_to_next,
        }

    return {
        "is_holiday": False,
        "name": None,
        "type": "none",
        "is_bakrid": False,
        "verified": True,
        "days_to_next_holiday": days_to_next,
    }
