"""Idempotent top-up of synthetic daily entries for the demo restaurant up to yesterday."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import math
from zoneinfo import ZoneInfo

import numpy as np
from sqlalchemy import func

from backend.config import Config
from backend.db import SessionLocal, init_db
from backend.external.holidays import get_holiday_context, get_holidays_for_year
from backend.external.weather import get_archive_weather, get_weather_for_date
from backend.models import DailyEntry, Item, Restaurant, RestaurantMember, User
from backend.seed.demo import (
    COUNT_ERROR_RATE,
    DEMO_ITEMS,
    MISSING_DAY_RATE,
    SPIKE_RATE,
    _dow_factor,
    _holiday_factor,
    _round_unit,
    _weather_factor,
    ensure_demo_suppliers,
)


def _today_in_tz(tz_name: str) -> date:
    try:
        return datetime.now(ZoneInfo(tz_name)).date()
    except Exception:
        return datetime.now(timezone.utc).date()


def _spec_for_item(item: Item):
    by_name = {s.name.strip().lower(): s for s in DEMO_ITEMS}
    spec = by_name.get(item.name.strip().lower())
    if spec:
        return spec
    from backend.seed.demo import DemoItemSpec

    cat = "meat" if item.shelf_life_days <= 1 else ("staple" if item.shelf_life_days >= 30 else "veg")
    return DemoItemSpec(item.name, item.unit, item.shelf_life_days, item.delivery_gap_days, item.cost_per_unit, 20.0, cat)


def topup_demo_entries(db=None, *, reference_today: date | None = None) -> dict:
    """Fill missing days for the demo restaurant up to yesterday (restaurant timezone).

    Leaves TODAY empty. All generated days before (yesterday - 1 day) are approved;
    the last 2 days ending at yesterday remain submitted so approvals can be demoed.
    Re-running when no whole-day gaps exist before today adds 0 rows.
    """
    init_db()
    own_session = db is None
    session = db if db is not None else SessionLocal()
    try:
        owner = (
            session.query(User)
            .filter(User.email == Config.DEMO_OWNER_EMAIL.lower())
            .first()
        )
        rest = None
        if owner:
            rest = (
                session.query(Restaurant)
                .filter(Restaurant.owner_id == owner.id)
                .order_by(Restaurant.id.asc())
                .first()
            )
        if rest is None:
            rest = (
                session.query(Restaurant)
                .filter(Restaurant.name.ilike("%Demo Non-Veg Kitchen%"))
                .first()
            )
        if rest is None:
            return {"skipped": True, "reason": "No demo restaurant found", "inserted": 0}

        today_tz = reference_today or _today_in_tz(rest.timezone)
        yesterday_tz = today_tz - timedelta(days=1)
        submitted_cutoff = yesterday_tz - timedelta(days=1)  # last 2 days: yesterday-1 & yesterday

        # Find manager & staff members for realistic attribution
        members = (
            session.query(RestaurantMember, User)
            .join(User, User.id == RestaurantMember.user_id)
            .filter(RestaurantMember.restaurant_id == rest.id)
            .all()
        )
        mgr_id = next((u.id for m, u in members if m.role == "manager"), owner.id if owner else rest.owner_id)
        staff_ids = [u.id for m, u in members if m.role == "staff"] or [mgr_id]

        items = (
            session.query(Item)
            .filter(Item.restaurant_id == rest.id, Item.is_active.is_(True))
            .order_by(Item.id.asc())
            .all()
        )
        if not items:
            return {"restaurant_id": rest.id, "inserted": 0, "dates_filled": []}

        ensure_demo_suppliers(session, rest.id)

        # Determine date bounds from existing entries strictly < today_tz
        existing_dates_rows = (
            session.query(DailyEntry.entry_date, func.count(DailyEntry.id))
            .filter(DailyEntry.restaurant_id == rest.id, DailyEntry.entry_date < today_tz)
            .group_by(DailyEntry.entry_date)
            .all()
        )
        counts_by_date = {d: c for d, c in existing_dates_rows}
        if not counts_by_date:
            return {"restaurant_id": rest.id, "inserted": 0, "dates_filled": []}

        first_date = min(counts_by_date.keys())
        missing_dates = [
            first_date + timedelta(days=off)
            for off in range((yesterday_tz - first_date).days + 1)
            if counts_by_date.get(first_date + timedelta(days=off), 0) == 0
        ]

        # Approve any submitted entries strictly older than the last 2 days
        stale_submitted = (
            session.query(DailyEntry)
            .filter(
                DailyEntry.restaurant_id == rest.id,
                DailyEntry.status == "submitted",
                DailyEntry.entry_date < submitted_cutoff,
            )
            .all()
        )
        for st in stale_submitted:
            st.status = "approved"
            st.approved_by = mgr_id
            st.approved_at = datetime.combine(st.entry_date, datetime.max.time(), tzinfo=timezone.utc)

        if not missing_dates:
            if stale_submitted:
                session.commit()
            return {
                "restaurant_id": rest.id,
                "restaurant_name": rest.name,
                "today_tz": today_tz.isoformat(),
                "yesterday_tz": yesterday_tz.isoformat(),
                "inserted": 0,
                "dates_filled": [],
            }

        # Pre-load weather and holidays maps using the same cached clients as demo.py
        min_gap = missing_dates[0]
        weather_map = get_archive_weather(
            rest.lat, rest.lon, min_gap, yesterday_tz, tz_name=rest.timezone, db=session
        )
        holidays_by_year = {
            yr: get_holidays_for_year(rest.country_code, yr, db=session)
            for yr in sorted({d.year for d in missing_dates})
        }

        inserted = 0
        for item in items:
            spec = _spec_for_item(item)
            # Load prior history for realistic rolling average + previous closing continuity
            prior_entries = (
                session.query(DailyEntry)
                .filter(
                    DailyEntry.restaurant_id == rest.id,
                    DailyEntry.item_id == item.id,
                    DailyEntry.entry_date < today_tz,
                )
                .order_by(DailyEntry.entry_date.asc())
                .all()
            )
            entry_by_date = {e.entry_date: e for e in prior_entries}
            rng = np.random.default_rng(Config.SEED + item.id * 1009 + missing_dates[0].toordinal())

            for day_idx, cur_date in enumerate(missing_dates):
                if cur_date in entry_by_date or cur_date >= today_tz:
                    continue

                # Determine most recent entry strictly before cur_date for prev_closing and MA7
                prev_rows = [e for d, e in sorted(entry_by_date.items()) if d < cur_date]
                if prev_rows:
                    prev_closing = float(prev_rows[-1].closing)
                    cons_history = [float(e.consumption) for e in prev_rows[-7:]]
                else:
                    prev_closing = _round_unit(spec.base_consumption * 0.25, spec.unit)
                    cons_history = []

                d_str = cur_date.isoformat()
                w = weather_map.get(d_str)
                if not w:
                    w = get_weather_for_date(
                        rest.lat, rest.lon, cur_date, tz_name=rest.timezone, db=session
                    )
                h_ctx = get_holiday_context(
                    cur_date,
                    rest.country_code,
                    db=session,
                    holidays_map=holidays_by_year.get(cur_date.year),
                )

                # Deterministic progression index relative to anchor date
                trend_days = max(0, (cur_date - date(2026, 5, 1)).days)

                if rng.random() < COUNT_ERROR_RATE:
                    err_mult = 1.0 + float(rng.choice([-0.02, 0.02]))
                    opening_raw = max(0.0, prev_closing * err_mult)
                else:
                    opening_raw = prev_closing
                opening = _round_unit(opening_raw, spec.unit)

                sigma = 0.10 if spec.category == "meat" else 0.07
                true_cons = (
                    spec.base_consumption
                    * _dow_factor(cur_date.weekday(), spec.category)
                    * _holiday_factor(h_ctx, spec.name, spec.category)
                    * _weather_factor(w)
                    * (1.0 + 0.0005 * trend_days)
                    * float(math.exp(rng.normal(0.0, sigma)))
                )

                if (cur_date - first_date).days % spec.delivery_gap_days == 0 or (
                    spec.delivery_gap_days > 1 and not prev_rows
                ):
                    recent_avg = float(np.mean(cons_history)) if cons_history else spec.base_consumption
                    base_rate = max(recent_avg, spec.base_consumption * 0.95)
                    if spec.shelf_life_days <= 1:
                        target_supply = base_rate * spec.delivery_gap_days * float(rng.uniform(1.02, 1.12))
                    else:
                        buffer_stock = 0.35 * spec.base_consumption
                        target_supply = (
                            base_rate * spec.delivery_gap_days * float(rng.uniform(1.04, 1.15))
                            + buffer_stock
                        )
                    delivered_raw = max(0.0, target_supply - opening)
                else:
                    delivered_raw = 0.0
                delivered = _round_unit(delivered_raw, spec.unit)

                available = opening + delivered
                actual_cons = min(available * 0.98, max(0.0, true_cons))

                is_spike = bool(rng.random() < SPIKE_RATE)
                handling_rate = float(rng.uniform(0.02, 0.06))
                spike_rate = float(rng.uniform(0.10, 0.25)) if is_spike else 0.0
                base_waste = actual_cons * (handling_rate + spike_rate)

                leftover_before_waste = max(0.0, available - actual_cons)
                if spec.shelf_life_days <= 1:
                    spoilage = leftover_before_waste * float(rng.uniform(0.75, 0.95))
                    waste_raw = min(leftover_before_waste, base_waste + spoilage)
                else:
                    waste_raw = min(leftover_before_waste, base_waste)

                wasted = min(_round_unit(waste_raw, spec.unit), available)
                closing_raw = max(0.0, available - actual_cons - wasted)
                closing = _round_unit(closing_raw, spec.unit)
                if closing + wasted > available:
                    closing = _round_unit(max(0.0, available - wasted), spec.unit)
                if closing + wasted > available:
                    wasted = round(max(0.0, available - closing), 4)

                consumption = round(opening + delivered - closing - wasted, 4)
                if consumption < 0:
                    closing = round(max(0.0, available - wasted), 4)
                    consumption = round(opening + delivered - closing - wasted, 4)

                is_submitted = cur_date >= submitted_cutoff
                staff_user_id = staff_ids[day_idx % len(staff_ids)]
                new_entry = DailyEntry(
                    restaurant_id=rest.id,
                    item_id=item.id,
                    entry_date=cur_date,
                    opening=opening,
                    delivered=delivered,
                    closing=closing,
                    wasted=wasted,
                    consumption=consumption,
                    status="submitted" if is_submitted else "approved",
                    entered_by=staff_user_id,
                    entered_by_role="staff",
                    approved_by=None if is_submitted else mgr_id,
                    approved_at=None
                    if is_submitted
                    else datetime.combine(cur_date, datetime.max.time(), tzinfo=timezone.utc),
                )
                session.add(new_entry)
                entry_by_date[cur_date] = new_entry
                inserted += 1

        session.commit()
        return {
            "restaurant_id": rest.id,
            "restaurant_name": rest.name,
            "today_tz": today_tz.isoformat(),
            "yesterday_tz": yesterday_tz.isoformat(),
            "inserted": inserted,
            "dates_filled": [d.isoformat() for d in missing_dates],
        }
    finally:
        if own_session:
            session.close()


if __name__ == "__main__":
    res = topup_demo_entries()
    print(res)
