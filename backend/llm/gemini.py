"""Gemini manager advice generator with strict no-cost JSON input and template fallback."""

import hashlib
import json
import logging
import os
import re
import time
from typing import Any

from backend.config import Config
from backend.ml.units import format_qty, round_display_qty

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You advise a restaurant manager. Use only numbers from the JSON; include item names and units. "
    "Don't compute or predict anything new. "
    "4 short bullets: what to order, what to prep less, why (weather or holiday), one waste tip."
)

ADVICE_LABEL = "AI advice (Gemini) — based on SmartStock's predictions"
TEMPLATE_ADVICE_LABEL = "SmartStock advice"

_PROBE_CACHE_TTL_SECONDS = 120.0
_LAST_GEMINI_PROBE: dict[str, Any] = {
    "signature": None,
    "status": None,
    "at": 0.0,
}


def reset_gemini_status_cache() -> None:
    """Reset cached Gemini status (primarily for tests)."""
    _LAST_GEMINI_PROBE["signature"] = None
    _LAST_GEMINI_PROBE["status"] = None
    _LAST_GEMINI_PROBE["at"] = 0.0


def _status_signature(key: str, model_name: str) -> str:
    key_hash = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12] if key else "none"
    return f"{key_hash}:{model_name}"


def _record_gemini_status(key: str, model_name: str, status: str) -> None:
    _LAST_GEMINI_PROBE["signature"] = _status_signature(key, model_name)
    _LAST_GEMINI_PROBE["status"] = status
    _LAST_GEMINI_PROBE["at"] = time.monotonic()


def classify_gemini_error(exc: Exception) -> str:
    """Map an SDK/network exception to a concise, secret-free reason label."""
    msg = str(exc).lower()
    cls_name = type(exc).__name__
    cls_lower = cls_name.lower()

    if (
        "429" in msg
        or "resource_exhausted" in msg
        or "quota" in msg
        or "rate limit" in msg
        or "too many requests" in msg
    ):
        return "quota"
    if (
        "401" in msg
        or "403" in msg
        or "api_key_invalid" in msg
        or "api key not valid" in msg
        or "unauthenticated" in msg
        or "permission_denied" in msg
        or "unauthorized" in msg
        or "invalid api key" in msg
    ):
        return "auth error"
    if (
        "404" in msg
        or "not_found" in msg
        or "not found" in msg
        or "is not supported" in msg
        or "unknown model" in msg
    ):
        return "model not found"
    if (
        "timeout" in msg
        or "timed out" in msg
        or "deadline_exceeded" in msg
        or "timeout" in cls_lower
    ):
        return "timeout"
    return f"sdk error ({cls_name})"


def get_gemini_health_status() -> str:
    """Return 'ok' or 'fallback:<reason>' for /api/health without exposing secrets."""
    key = (os.getenv("GEMINI_API_KEY") or Config.GEMINI_API_KEY or "").strip()
    model_name = (os.getenv("GEMINI_MODEL") or Config.GEMINI_MODEL or "gemini-3-flash-preview").strip()
    if not key:
        return "fallback:missing key"
    if not model_name:
        return "fallback:model not found"

    sig = _status_signature(key, model_name)
    now = time.monotonic()
    if (
        _LAST_GEMINI_PROBE["signature"] == sig
        and _LAST_GEMINI_PROBE["status"]
        and (now - float(_LAST_GEMINI_PROBE["at"] or 0.0)) < _PROBE_CACHE_TTL_SECONDS
    ):
        return str(_LAST_GEMINI_PROBE["status"])

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=key,
            http_options=types.HttpOptions(api_version="v1beta", timeout=10000),
        )
        client.models.get(model=model_name)
        _record_gemini_status(key, model_name, "ok")
        return "ok"
    except Exception as exc:
        reason = classify_gemini_error(exc)
        status = f"fallback:{reason}"
        _record_gemini_status(key, model_name, status)
        return status


def _sanitize_advice_data(obj: Any) -> Any:
    """Recursively strip cost fields and any null/empty values from advice payloads."""
    forbidden = {
        "cost_per_unit",
        "order_value",
        "total_order_value",
        "food_cost",
        "waste_cost",
        "total_cost",
    }
    if isinstance(obj, dict):
        cleaned: dict[str, Any] = {}
        for k, v in obj.items():
            if k in forbidden:
                continue
            cv = _sanitize_advice_data(v)
            if cv is None:
                continue
            if isinstance(cv, str) and not cv.strip():
                continue
            if isinstance(cv, (list, dict)) and len(cv) == 0:
                continue
            cleaned[k] = cv
        return cleaned
    if isinstance(obj, list):
        items = []
        for x in obj:
            cx = _sanitize_advice_data(x)
            if cx is None:
                continue
            if isinstance(cx, str) and not cx.strip():
                continue
            if isinstance(cx, (list, dict)) and len(cx) == 0:
                continue
            items.append(cx)
        return items
    if isinstance(obj, str):
        return obj.strip()
    return obj


def _strip_costs_recursive(obj: Any) -> Any:
    return _sanitize_advice_data(obj)


def build_advice_payload(
    for_date: str,
    predictions_data: dict,
    orders_data: dict,
) -> dict:
    """Build sanitized, cost-free, null-free context JSON for Gemini/template advice."""
    preds = predictions_data.get("predictions") or []
    orders = orders_data.get("orders") or []

    order_lines = []
    for o in orders:
        if (o.get("order_qty") or 0) <= 0:
            continue
        line: dict[str, Any] = {
            "item": o["item_name"],
            "unit": o["unit"],
            "quantity": round_display_qty(o["order_qty"], o["unit"], step_half_kg=True),
            "days covered": o["cover_days"],
        }
        notes = str(o.get("reason") or "").strip()
        if notes:
            line["notes"] = notes
        order_lines.append(line)

    forecast_lines = []
    prep_less = []
    for p in preds:
        if p.get("model") == "none" or p.get("predicted_consumption") is None:
            continue
        exp_cons = round_display_qty(p["predicted_consumption"], p["unit"])
        exp_waste = round_display_qty(p.get("predicted_waste"), p["unit"])
        reduce_prep = round_display_qty(p.get("prep_less_qty"), p["unit"], step_half_kg=True)
        item_entry: dict[str, Any] = {
            "item": p["item_name"],
            "unit": p["unit"],
            "model": p["model"],
            "expected consumption": exp_cons,
        }
        if exp_waste is not None:
            item_entry["expected waste"] = exp_waste
        if reduce_prep is not None:
            item_entry["reduce prep by"] = reduce_prep
        forecast_lines.append(item_entry)

        if p.get("predicted_waste") is not None and (p.get("prep_less_qty") or 0) > 0:
            prep_less.append(
                {
                    "item": p["item_name"],
                    "unit": p["unit"],
                    "expected consumption": exp_cons,
                    "expected waste": exp_waste,
                    "reduce prep by": reduce_prep,
                }
            )

    rising_waste = sorted(
        prep_less,
        key=lambda x: float(x.get("expected waste") or 0.0),
        reverse=True,
    )[:3]

    w_raw = predictions_data.get("weather") or {}
    h_raw = predictions_data.get("holiday") or {}
    weather_plain: dict[str, Any] = {}
    if w_raw.get("temp_max") is not None:
        weather_plain["max temperature (°C)"] = w_raw["temp_max"]
    if w_raw.get("precipitation") is not None:
        weather_plain["rain (mm)"] = w_raw["precipitation"]
    if weather_plain or w_raw.get("heavy_rain"):
        weather_plain["heavy rain expected"] = bool(w_raw.get("heavy_rain"))

    holiday_plain: dict[str, Any] = {"is holiday": bool(h_raw.get("is_holiday"))}
    if h_raw.get("name"):
        holiday_plain["holiday name"] = str(h_raw["name"]).strip()
    if h_raw.get("type") and str(h_raw.get("type")).strip() != "none":
        holiday_plain["holiday demand type"] = str(h_raw["type"]).strip()
    if h_raw.get("days_to_next_holiday") is not None:
        holiday_plain["days to next holiday"] = h_raw["days_to_next_holiday"]

    payload = {
        "date": for_date,
        "recommended orders": order_lines,
        "expected demand and prep adjustments": forecast_lines,
        "highest waste risk items": rising_waste,
        "weather forecast": weather_plain,
        "holiday context": holiday_plain,
    }
    return _sanitize_advice_data(payload)


def _template_bullets(context: dict) -> list[str]:
    orders = context.get("recommended orders") or context.get("orders_to_place") or []
    rising = context.get("highest waste risk items") or context.get("rising_waste_items") or []
    weather = context.get("weather forecast") or context.get("weather") or {}
    holiday = context.get("holiday context") or context.get("holiday") or {}

    if orders:
        top_orders = ", ".join(
            f"{format_qty(o.get('quantity', o.get('order_qty')), o['unit'], step_half_kg=True)} {o['unit']} {o.get('item', o.get('item_name'))}"
            for o in orders[:3]
        )
        b1 = f"Order {top_orders} to cover upcoming delivery gaps."
    else:
        b1 = "No immediate orders needed based on current forecasts and usable stock."

    if rising:
        top_w = rising[0]
        w_name = top_w.get("item", top_w.get("item_name"))
        w_qty = top_w.get("reduce prep by", top_w.get("prep_less_qty"))
        w_exp = top_w.get("expected waste", top_w.get("predicted_waste"))
        b2 = (
            f"Prep about {format_qty(w_qty, top_w['unit'], step_half_kg=True)} {top_w['unit']} less {w_name} "
            f"(expected waste {format_qty(w_exp, top_w['unit'])} {top_w['unit']})."
        )
    else:
        b2 = "Not enough history yet for waste-reduction prep adjustments."

    reasons = []
    is_hol = holiday.get("is holiday", holiday.get("is_holiday"))
    hol_name = holiday.get("holiday name", holiday.get("name"))
    hol_type = holiday.get("holiday demand type", holiday.get("type", "general"))
    days_next = holiday.get("days to next holiday", holiday.get("days_to_next_holiday"))
    if is_hol and hol_name:
        reasons.append(f"Holiday impact: {hol_name} ({hol_type})")
    elif days_next is not None:
        n_days = int(days_next)
        reasons.append(f"Next holiday in {n_days} day{'s' if n_days != 1 else ''}")

    t_max = weather.get("max temperature (°C)", weather.get("temp_max"))
    rain_mm = weather.get("rain (mm)", weather.get("precipitation", 0))
    heavy_rain = weather.get("heavy rain expected", weather.get("heavy_rain"))
    if t_max is not None:
        rain_note = "heavy rain expected" if heavy_rain else f"rain {rain_mm} mm"
        reasons.append(f"Weather forecast: {t_max}°C max, {rain_note}")
    b3 = ". ".join(reasons) + "." if reasons else "No active weather or holiday demand shifts detected for this date."

    if rising:
        names = ", ".join(r.get("item", r.get("item_name")) for r in rising[:2])
        b4 = f"Batch-prep {names} closer to service hours and review closing counts before next order."
    else:
        b4 = "Keep logging daily closing and waste quantities consistently to unlock ML forecasts."

    return [b1, b2, b3, b4]


def _parse_bullets(raw_text: str) -> list[str]:
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    bullets = []
    for ln in lines:
        cleaned = re.sub(r"^(?:[-*•]+|\d+[.)])\s*", "", ln).strip()
        if cleaned:
            bullets.append(cleaned)
    return bullets[:4]


def generate_advice(context: dict, api_key: str | None = None) -> dict:
    """Generate 4 concise manager bullets via Gemini, falling back to deterministic template."""
    safe_context = _sanitize_advice_data(context)
    has_signal = bool(
        safe_context.get("recommended orders")
        or safe_context.get("orders_to_place")
        or safe_context.get("expected demand and prep adjustments")
        or safe_context.get("highest waste risk items")
        or safe_context.get("rising_waste_items")
    )
    key = (api_key if api_key is not None else (os.getenv("GEMINI_API_KEY") or Config.GEMINI_API_KEY or "")).strip()
    model_name = (os.getenv("GEMINI_MODEL") or Config.GEMINI_MODEL or "gemini-3-flash-preview").strip()

    if not key:
        logger.warning("Gemini insights fallback (model=%s): missing key", model_name)
        _record_gemini_status(key, model_name, "fallback:missing key")
    elif not has_signal:
        logger.info("Gemini insights skipped (model=%s): insufficient signal, using template", model_name)
    else:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(
                api_key=key,
                http_options=types.HttpOptions(api_version="v1beta", timeout=30000),
            )
            resp = client.models.generate_content(
                model=model_name,
                contents=json.dumps(safe_context),
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    temperature=0.2,
                    thinking_config=types.ThinkingConfig(thinking_budget=256),
                ),
            )
            raw_text = (getattr(resp, "text", None) or "").strip()
            bullets = _parse_bullets(raw_text)
            if bullets:
                _record_gemini_status(key, model_name, "ok")
                formatted_text = "\n".join(f"- {b}" for b in bullets)
                return {
                    "source": "gemini",
                    "text": formatted_text,
                    "bullets": bullets,
                    "label": ADVICE_LABEL,
                }
            logger.warning("Gemini insights fallback (model=%s): empty response", model_name)
            _record_gemini_status(key, model_name, "fallback:empty response")
        except Exception as exc:
            reason = classify_gemini_error(exc)
            logger.warning("Gemini insights fallback (model=%s): %s", model_name, reason)
            _record_gemini_status(key, model_name, f"fallback:{reason}")

    bullets = _template_bullets(safe_context)
    return {
        "source": "template",
        "text": "\n".join(f"- {b}" for b in bullets),
        "bullets": bullets,
        "label": TEMPLATE_ADVICE_LABEL,
    }


def _call_gemini_vision(
    prompt: str,
    image_bytes: bytes,
    mime_type: str,
    model_name: str,
    api_key: str,
) -> str:
    """Call Gemini multimodal API to read a stock sheet image into JSON."""
    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(api_version="v1beta", timeout=30000),
    )
    resp = client.models.generate_content(
        model=model_name,
        contents=[
            prompt,
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
        ],
        config=types.GenerateContentConfig(
            temperature=0.1,
            response_mime_type="application/json",
        ),
    )
    return (getattr(resp, "text", None) or "").strip()


def _parse_and_validate_ai_rows(raw_text: str, default_date: str) -> list[dict] | None:
    if not raw_text:
        return None
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
    except Exception:
        return None
    if not isinstance(parsed, dict) or not isinstance(parsed.get("rows"), list):
        return None
    valid_rows: list[dict] = []
    for row in parsed["rows"]:
        if not isinstance(row, dict):
            return None
        item = str(row.get("item") or "").strip()
        if not item:
            return None
        if "opening" not in row or "closing" not in row:
            return None
        valid_rows.append(
            {
                "date": str(row.get("date") or default_date).strip() or default_date,
                "item": item,
                "opening": row.get("opening"),
                "delivered": row.get("delivered", 0),
                "closing": row.get("closing"),
                "wasted": row.get("wasted", 0),
            }
        )
    return valid_rows if valid_rows else None


def extract_stock_rows_from_images(
    images: list[tuple[bytes, str]],
    *,
    item_names: list[str],
    default_date: str,
    api_key: str | None = None,
) -> list[dict] | None:
    """Extract stock ledger rows from validated document images via Gemini (1 retry on invalid output)."""
    key = (api_key if api_key is not None else (os.getenv("GEMINI_API_KEY") or Config.GEMINI_API_KEY or "")).strip()
    model_name = (os.getenv("GEMINI_MODEL") or Config.GEMINI_MODEL or "gemini-3-flash-preview").strip()
    if not key:
        return None

    known_list = ", ".join(item_names[:40]) if item_names else "Chicken, Rice, Tomato"
    base_prompt = (
        "Read this kitchen stock log / invoice image and extract inventory counts ONLY. "
        "Do NOT include any prices or monetary amounts. "
        f"Default date if blank is {default_date}. Known item names: {known_list}. "
        'Reply ONLY with strict JSON matching schema: '
        '{"rows":[{"date":"YYYY-MM-DD","item":"string","opening":0,"delivered":0,"closing":0,"wasted":0}]}.'
    )

    all_rows: list[dict] = []
    for image_bytes, mime_type in images:
        page_rows = None
        for attempt in range(2):
            prompt = (
                base_prompt
                if attempt == 0
                else base_prompt + " CRITICAL: Return valid raw JSON with a non-empty 'rows' array only."
            )
            try:
                raw_reply = _call_gemini_vision(prompt, image_bytes, mime_type, model_name, key)
            except Exception:
                raw_reply = ""
            page_rows = _parse_and_validate_ai_rows(raw_reply, default_date)
            if page_rows is not None:
                break
        if page_rows is None:
            return None
        all_rows.extend(page_rows)

    return all_rows if all_rows else None
