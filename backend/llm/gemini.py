"""Gemini manager advice generator with strict no-cost JSON input and template fallback."""

import json
import os
import re
from typing import Any

from backend.config import Config
from backend.ml.units import format_qty, round_display_qty

SYSTEM_PROMPT = (
    "You advise a restaurant manager. Use only numbers from the JSON; include item names and units. "
    "Don't compute or predict anything new. "
    "4 short bullets: what to order, what to prep less, why (weather or holiday), one waste tip."
)

ADVICE_LABEL = "AI advice (Gemini) — based on SmartStock's predictions"


def _strip_costs_recursive(obj: Any) -> Any:
    forbidden = {
        "cost_per_unit",
        "order_value",
        "total_order_value",
        "food_cost",
        "waste_cost",
        "total_cost",
    }
    if isinstance(obj, dict):
        return {k: _strip_costs_recursive(v) for k, v in obj.items() if k not in forbidden}
    if isinstance(obj, list):
        return [_strip_costs_recursive(x) for x in obj]
    return obj


def build_advice_payload(
    for_date: str,
    predictions_data: dict,
    orders_data: dict,
) -> dict:
    """Build sanitized, cost-free context JSON for Gemini/template advice."""
    preds = predictions_data.get("predictions") or []
    orders = orders_data.get("orders") or []

    order_lines = [
        {
            "item_name": o["item_name"],
            "unit": o["unit"],
            "order_qty": round_display_qty(o["order_qty"], o["unit"], step_half_kg=True),
            "cover_days": o["cover_days"],
            "reason": o.get("reason", ""),
        }
        for o in orders
        if (o.get("order_qty") or 0) > 0
    ]

    prep_less = [
        {
            "item_name": p["item_name"],
            "unit": p["unit"],
            "predicted_consumption": round_display_qty(p["predicted_consumption"], p["unit"]),
            "predicted_waste": round_display_qty(p["predicted_waste"], p["unit"]),
            "prep_less_qty": round_display_qty(p["prep_less_qty"], p["unit"], step_half_kg=True),
        }
        for p in preds
        if p.get("predicted_waste") is not None and (p.get("prep_less_qty") or 0) > 0
    ]

    rising_waste = sorted(
        prep_less,
        key=lambda x: float(x.get("predicted_waste") or 0.0),
        reverse=True,
    )[:3]

    payload = {
        "for_date": for_date,
        "orders_to_place": order_lines,
        "predictions": [
            {
                "item_name": p["item_name"],
                "unit": p["unit"],
                "model": p["model"],
                "predicted_consumption": round_display_qty(p["predicted_consumption"], p["unit"]),
                "predicted_waste": round_display_qty(p["predicted_waste"], p["unit"]),
                "prep_less_qty": round_display_qty(p["prep_less_qty"], p["unit"], step_half_kg=True),
            }
            for p in preds
        ],
        "rising_waste_items": rising_waste,
        "weather": predictions_data.get("weather") or {},
        "holiday": predictions_data.get("holiday") or {},
    }
    return _strip_costs_recursive(payload)


def _template_bullets(context: dict) -> list[str]:
    orders = context.get("orders_to_place") or []
    rising = context.get("rising_waste_items") or []
    weather = context.get("weather") or {}
    holiday = context.get("holiday") or {}

    if orders:
        top_orders = ", ".join(
            f"{format_qty(o['order_qty'], o['unit'], step_half_kg=True)} {o['unit']} {o['item_name']}" for o in orders[:3]
        )
        b1 = f"Order {top_orders} to cover upcoming delivery gaps."
    else:
        b1 = "No immediate orders needed based on current forecasts and usable stock."

    if rising:
        top_w = rising[0]
        b2 = (
            f"Prep about {format_qty(top_w['prep_less_qty'], top_w['unit'], step_half_kg=True)} {top_w['unit']} less {top_w['item_name']} "
            f"(predicted waste {format_qty(top_w['predicted_waste'], top_w['unit'])} {top_w['unit']})."
        )
    else:
        b2 = "Not enough history yet for waste-reduction prep adjustments."

    reasons = []
    if holiday.get("is_holiday") and holiday.get("name"):
        reasons.append(f"Holiday impact: {holiday['name']} ({holiday.get('type', 'general')})")
    elif holiday.get("days_to_next_holiday") is not None:
        reasons.append(f"Next holiday in {holiday['days_to_next_holiday']} days")
    if weather.get("temp_max") is not None:
        rain_note = "heavy rain expected" if weather.get("heavy_rain") else f"precip {weather.get('precipitation', 0)} mm"
        reasons.append(f"Weather forecast: {weather['temp_max']} C max, {rain_note}")
    b3 = ". ".join(reasons) + "." if reasons else "No active weather or holiday demand shifts detected for this date."

    if rising:
        names = ", ".join(r["item_name"] for r in rising[:2])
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
    safe_context = _strip_costs_recursive(context)
    key = (api_key if api_key is not None else (os.getenv("GEMINI_API_KEY") or Config.GEMINI_API_KEY or "")).strip()
    model_name = (os.getenv("GEMINI_MODEL") or Config.GEMINI_MODEL or "gemini-3-flash-preview").strip()

    if key:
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
                formatted_text = "\n".join(f"- {b}" for b in bullets)
                return {
                    "source": "gemini",
                    "text": formatted_text,
                    "bullets": bullets,
                    "label": ADVICE_LABEL,
                }
        except Exception:
            pass

    bullets = _template_bullets(safe_context)
    return {
        "source": "template",
        "text": "\n".join(f"- {b}" for b in bullets),
        "bullets": bullets,
        "label": ADVICE_LABEL,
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
