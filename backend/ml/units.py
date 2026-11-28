"""Unit-aware quantity rounding and trailing-zero-free formatting helpers."""

from __future__ import annotations

import math


def round_display_qty(value: float | int | None, unit: str, *, step_half_kg: bool = False) -> float | int | None:
    """Round quantity by unit: pcs->int, kg->0.5 step or 1dp, L->1dp; whole floats become int."""
    if value is None:
        return None
    val = max(0.0, float(value))
    if unit == "pcs":
        return int(round(val))
    if unit == "kg" and step_half_kg:
        rounded = round(round(val * 2.0) / 2.0, 1)
    else:
        rounded = round(val, 1)
    if abs(rounded - round(rounded)) < 1e-9:
        return int(round(rounded))
    return rounded


def format_qty(value: float | int | None, unit: str = "", *, step_half_kg: bool = False) -> str:
    """Format a quantity for text/reasons/messages without trailing `.0`."""
    if value is None:
        return "0"
    r = round_display_qty(value, unit or "kg", step_half_kg=step_half_kg)
    if isinstance(r, int):
        return str(r)
    return f"{float(r):g}"
