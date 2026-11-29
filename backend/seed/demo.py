"""Deterministic 200-day synthetic demo data seeder matching PLAN.md Section 5."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import math
import os
import numpy as np

from backend.auth.passwords import hash_password
from backend.config import Config
from backend.db import SessionLocal, init_db, reset_postgres_sequences
from backend.external.geocode import geocode_city
from backend.external.holidays import get_holiday_context, get_holidays_for_year
from backend.external.weather import get_archive_weather
from backend.models import (
    AlertDismissal,
    AuditLog,
    DailyEntry,
    Device,
    EntryCorrection,
    ExternalCache,
    ImportJob,
    Insight,
    Item,
    OrderSuggestion,
    Prediction,
    PurchaseOrder,
    Restaurant,
    RestaurantMember,
    ScaleReading,
    Supplier,
    User,
)
from backend.routes.devices import generate_device_token, hash_device_token

DEMO_START_DATE = date(2026, 5, 1)
DEMO_DAYS = 200
DEMO_END_DATE = DEMO_START_DATE + timedelta(days=DEMO_DAYS - 1)  # 2026-11-16

MISSING_DAY_RATE = 0.03
SPIKE_RATE = 0.03
COUNT_ERROR_RATE = 0.05
SUBMITTED_TAIL_DAYS = 3


@dataclass(frozen=True)
class DemoItemSpec:
    name: str
    unit: str
    shelf_life_days: int
    delivery_gap_days: int
    cost_per_unit: float
    base_consumption: float
    category: str  # "meat" | "non_meat" | "staple" | "veg"


DEMO_ITEMS: list[DemoItemSpec] = [
    DemoItemSpec("Chicken", "kg", 1, 1, 240.0, 36.0, "meat"),
    DemoItemSpec("Mutton", "kg", 1, 1, 720.0, 15.0, "meat"),
    DemoItemSpec("Fish", "kg", 1, 1, 380.0, 12.0, "meat"),
    DemoItemSpec("Eggs", "pcs", 7, 3, 7.0, 140.0, "non_meat"),
    DemoItemSpec("Rice", "kg", 180, 7, 68.0, 28.0, "staple"),
    DemoItemSpec("Cooking oil", "L", 90, 7, 145.0, 9.0, "staple"),
    DemoItemSpec("Onion", "kg", 14, 3, 42.0, 16.0, "veg"),
    DemoItemSpec("Tomato", "kg", 5, 2, 38.0, 14.0, "veg"),
]


def _round_unit(value: float, unit: str) -> float:
    if unit == "kg":
        return round(round(value * 2.0) / 2.0, 2)
    return float(round(value))


def _dow_factor(weekday: int, category: str) -> float:
    is_meat = category == "meat"
    if weekday == 0:  # Mon
        return 0.95
    if weekday == 1:  # Tue
        return 0.85 if is_meat else 0.92
    if weekday == 2:  # Wed
        return 0.95
    if weekday == 3:  # Thu
        return 0.90 if is_meat else 0.95
    if weekday == 4:  # Fri
        return 1.05
    if weekday == 5:  # Sat
        return 1.20
    return 1.35  # Sun


def _holiday_factor(h_ctx: dict, item_name: str, category: str) -> float:
    if not h_ctx["is_holiday"]:
        return 1.0
    h_type = h_ctx["type"]
    is_meat = category == "meat"
    if h_type == "non_veg_peak":
        if h_ctx.get("is_bakrid") and item_name == "Mutton":
            return 1.80
        return 1.40 if is_meat else 1.15
    if h_type == "non_veg_dip":
        return 0.60 if is_meat else 1.00
    return 1.15  # general


def _weather_factor(w: dict) -> float:
    factor = 1.0
    precip = float(w.get("precipitation") or 0.0)
    temp_max = float(w.get("temp_max") or 30.0)
    if precip > 10.0:
        factor *= 0.90
    if temp_max > 38.0:
        factor *= 0.95
    return factor


DEMO_SUPPLIER_GROUPS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("Deccan Fresh Meats & Seafood", ("Chicken", "Mutton", "Fish"), "Daily 6 AM fresh meat & seafood delivery"),
    ("Annapurna Eggs & Staples", ("Eggs", "Rice", "Cooking oil"), "Scheduled pantry & egg wholesaler"),
    ("Rythu Fresh Vegetables", ("Onion", "Tomato"), "Farm-fresh produce vendor"),
)


def ensure_demo_suppliers(db, restaurant_id: int) -> list[Supplier]:
    """Idempotently create the 3 demo suppliers and link demo items to them."""
    phone = (Config.DEMO_SUPPLIER_PHONE or "919000000000").strip()
    existing_sups = {
        s.name.strip().lower(): s
        for s in db.query(Supplier).filter(Supplier.restaurant_id == restaurant_id).all()
    }
    items_by_name = {
        it.name.strip().lower(): it
        for it in db.query(Item).filter(Item.restaurant_id == restaurant_id).all()
    }
    created_or_kept: list[Supplier] = []
    for sup_name, item_names, notes in DEMO_SUPPLIER_GROUPS:
        sup = existing_sups.get(sup_name.lower())
        if not sup:
            sup = Supplier(
                restaurant_id=restaurant_id,
                name=sup_name,
                phone=phone,
                whatsapp_phone=phone,
                notes=notes,
                is_active=True,
            )
            db.add(sup)
            db.flush()
            existing_sups[sup_name.lower()] = sup
        created_or_kept.append(sup)
        for iname in item_names:
            it = items_by_name.get(iname.lower())
            if it and it.supplier_id is None:
                it.supplier_id = sup.id
    return created_or_kept


def _purge_restaurant(db, restaurant_id: int) -> None:
    entry_ids = [
        r[0]
        for r in db.query(DailyEntry.id).filter(DailyEntry.restaurant_id == restaurant_id).all()
    ]
    if entry_ids:
        db.query(EntryCorrection).filter(EntryCorrection.entry_id.in_(entry_ids)).delete(
            synchronize_session=False
        )
    db.query(ScaleReading).filter(ScaleReading.restaurant_id == restaurant_id).delete(
        synchronize_session=False
    )
    db.query(DailyEntry).filter(DailyEntry.restaurant_id == restaurant_id).delete(
        synchronize_session=False
    )
    db.query(Device).filter(Device.restaurant_id == restaurant_id).delete(
        synchronize_session=False
    )
    db.query(Prediction).filter(Prediction.restaurant_id == restaurant_id).delete(
        synchronize_session=False
    )
    db.query(OrderSuggestion).filter(OrderSuggestion.restaurant_id == restaurant_id).delete(
        synchronize_session=False
    )
    db.query(Insight).filter(Insight.restaurant_id == restaurant_id).delete(
        synchronize_session=False
    )
    db.query(PurchaseOrder).filter(PurchaseOrder.restaurant_id == restaurant_id).delete(
        synchronize_session=False
    )
    db.query(ImportJob).filter(ImportJob.restaurant_id == restaurant_id).delete(
        synchronize_session=False
    )
    db.query(AlertDismissal).filter(AlertDismissal.restaurant_id == restaurant_id).delete(
        synchronize_session=False
    )
    db.query(ExternalCache).filter(
        (ExternalCache.key.like(f"alerts:{restaurant_id}:%"))
        | (ExternalCache.key.like(f"prep:{restaurant_id}:%"))
    ).delete(synchronize_session=False)
    db.query(AuditLog).filter(AuditLog.restaurant_id == restaurant_id).delete(
        synchronize_session=False
    )
    db.query(Item).filter(Item.restaurant_id == restaurant_id).delete(
        synchronize_session=False
    )
    db.query(Supplier).filter(Supplier.restaurant_id == restaurant_id).delete(
        synchronize_session=False
    )
    member_ids = [
        r[0]
        for r in db.query(RestaurantMember.user_id)
        .filter(RestaurantMember.restaurant_id == restaurant_id)
        .all()
    ]
    db.query(RestaurantMember).filter(
        RestaurantMember.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    db.query(Restaurant).filter(Restaurant.id == restaurant_id).delete(
        synchronize_session=False
    )
    if member_ids:
        db.query(User).filter(User.id.in_(member_ids)).delete(synchronize_session=False)


def seed_demo(skip_if_exists: bool = False) -> dict:
    """Seed Demo Non-Veg Kitchen (200 days) + Test Owner B into the database."""
    init_db()
    db = SessionLocal()
    try:
        existing_owner = (
            db.query(User).filter(User.email == Config.DEMO_OWNER_EMAIL.lower()).first()
        )
        if existing_owner and skip_if_exists:
            return {"skipped": True}

        # Clean previous demo / Owner B records if re-seeding
        for email in (Config.DEMO_OWNER_EMAIL.lower(), "owner.b@smartstock.app"):
            old_owner = db.query(User).filter(User.email == email).first()
            if old_owner:
                for rest in (
                    db.query(Restaurant).filter(Restaurant.owner_id == old_owner.id).all()
                ):
                    _purge_restaurant(db, rest.id)
                db.delete(old_owner)
        for orphan_email in (
            Config.DEMO_MANAGER_EMAIL.lower(),
            Config.DEMO_STAFF1_EMAIL.lower(),
            Config.DEMO_STAFF2_EMAIL.lower(),
            Config.DEMO_MANAGER2_EMAIL.lower(),
            Config.DEMO_STAFF3_EMAIL.lower(),
        ):
            orphan = db.query(User).filter(User.email == orphan_email).first()
            if orphan:
                db.query(RestaurantMember).filter(RestaurantMember.user_id == orphan.id).delete(
                    synchronize_session=False
                )
                db.delete(orphan)
        db.commit()

        # Geocode demo city
        geo = geocode_city(Config.DEMO_CITY, Config.DEMO_COUNTRY_CODE, db=db)
        if geo:
            lat, lon, tz = geo[0]["lat"], geo[0]["lon"], geo[0]["timezone"]
            cc = geo[0]["country_code"]
        else:
            lat, lon, tz, cc = 17.38405, 78.45636, "Asia/Kolkata", Config.DEMO_COUNTRY_CODE

        # Fetch real archive weather & holidays
        weather_map = get_archive_weather(
            lat, lon, DEMO_START_DATE, DEMO_END_DATE, tz_name=tz, db=db
        )
        holidays_map = get_holidays_for_year(cc, DEMO_START_DATE.year, db=db)

        # Create Demo Owner, Restaurant, Manager, Staff
        demo_owner = User(
            name="Demo Owner",
            email=Config.DEMO_OWNER_EMAIL.lower(),
            password_hash=hash_password(Config.DEMO_OWNER_PASSWORD),
            role="owner",
            is_active=True,
        )
        db.add(demo_owner)
        db.flush()

        demo_rest = Restaurant(
            owner_id=demo_owner.id,
            name="Demo Non-Veg Kitchen",
            city=Config.DEMO_CITY,
            country_code=cc,
            lat=lat,
            lon=lon,
            timezone=tz,
        )
        db.add(demo_rest)
        db.flush()

        demo_mgr = User(
            name="Demo Manager",
            email=Config.DEMO_MANAGER_EMAIL.lower(),
            password_hash=hash_password(Config.DEMO_MANAGER_PASSWORD),
            role="manager",
            created_by=demo_owner.id,
            is_active=True,
        )
        demo_s1 = User(
            name="Demo Staff 1",
            email=Config.DEMO_STAFF1_EMAIL.lower(),
            password_hash=hash_password(Config.DEMO_STAFF_PASSWORD),
            role="staff",
            created_by=demo_owner.id,
            is_active=True,
        )
        demo_s2 = User(
            name="Demo Staff 2",
            email=Config.DEMO_STAFF2_EMAIL.lower(),
            password_hash=hash_password(Config.DEMO_STAFF_PASSWORD),
            role="staff",
            created_by=demo_owner.id,
            is_active=True,
        )
        db.add_all([demo_mgr, demo_s1, demo_s2])
        db.flush()

        db.add_all(
            [
                RestaurantMember(
                    user_id=demo_mgr.id,
                    restaurant_id=demo_rest.id,
                    role="manager",
                    created_by=demo_owner.id,
                ),
                RestaurantMember(
                    user_id=demo_s1.id,
                    restaurant_id=demo_rest.id,
                    role="staff",
                    created_by=demo_owner.id,
                ),
                RestaurantMember(
                    user_id=demo_s2.id,
                    restaurant_id=demo_rest.id,
                    role="staff",
                    created_by=demo_owner.id,
                ),
            ]
        )

        # Create 8 items
        item_rows: list[tuple[Item, DemoItemSpec]] = []
        for spec in DEMO_ITEMS:
            it = Item(
                restaurant_id=demo_rest.id,
                name=spec.name,
                unit=spec.unit,
                shelf_life_days=spec.shelf_life_days,
                delivery_gap_days=spec.delivery_gap_days,
                cost_per_unit=spec.cost_per_unit,
                is_active=True,
            )
            db.add(it)
            item_rows.append((it, spec))
        db.flush()
        ensure_demo_suppliers(db, demo_rest.id)

        rng = np.random.default_rng(Config.SEED)
        total_slots = 0
        missing_count = 0
        spike_count = 0
        inserted_rows = 0
        demo_entries_batch: list[DailyEntry] = []

        for item, spec in item_rows:
            cons_history: list[float] = []
            # Initial stock buffer
            prev_closing = _round_unit(
                spec.base_consumption * (0.25 if spec.shelf_life_days <= 1 else spec.delivery_gap_days * 0.7),
                spec.unit,
            )

            for day_idx in range(DEMO_DAYS):
                cur_date = DEMO_START_DATE + timedelta(days=day_idx)
                d_str = cur_date.isoformat()
                w = weather_map.get(d_str, {"temp_max": 31.0, "precipitation": 0.0, "heavy_rain": False})
                h_ctx = get_holiday_context(cur_date, cc, db=db, holidays_map=holidays_map)

                # Opening = previous closing with +/-2% count error on 5% of days
                if day_idx > 0 and rng.random() < COUNT_ERROR_RATE:
                    err_mult = 1.0 + float(rng.choice([-0.02, 0.02]))
                    opening_raw = max(0.0, prev_closing * err_mult)
                else:
                    opening_raw = prev_closing
                opening = _round_unit(opening_raw, spec.unit)

                # True consumption formula from Section 5
                sigma = 0.10 if spec.category == "meat" else 0.07
                true_cons = (
                    spec.base_consumption
                    * _dow_factor(cur_date.weekday(), spec.category)
                    * _holiday_factor(h_ctx, spec.name, spec.category)
                    * _weather_factor(w)
                    * (1.0 + 0.0005 * day_idx)
                    * float(math.exp(rng.normal(0.0, sigma)))
                )

                # Deliveries on item's delivery gap, sized by last week's average + buffer + noise
                if day_idx % spec.delivery_gap_days == 0:
                    recent_avg = (
                        float(np.mean(cons_history[-7:]))
                        if cons_history
                        else spec.base_consumption
                    )
                    base_rate = max(recent_avg, spec.base_consumption * 0.95)
                    if spec.shelf_life_days <= 1:
                        target_supply = base_rate * spec.delivery_gap_days * float(
                            rng.uniform(1.02, 1.12)
                        )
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
                # Cap consumption within available stock so physical balance holds
                actual_cons = min(available * 0.98, max(0.0, true_cons))

                # Waste = perishable leftover past shelf life + 2-6% handling waste + ~3% spikes (10-25%)
                is_spike = bool(rng.random() < SPIKE_RATE)
                handling_rate = float(rng.uniform(0.02, 0.06))
                spike_rate = float(rng.uniform(0.10, 0.25)) if is_spike else 0.0
                base_waste = actual_cons * (handling_rate + spike_rate)

                leftover_before_waste = max(0.0, available - actual_cons)
                if spec.shelf_life_days <= 1:
                    # Perishable carryover spoils ~75-95% of remaining leftover
                    spoilage = leftover_before_waste * float(rng.uniform(0.75, 0.95))
                    waste_raw = min(leftover_before_waste, base_waste + spoilage)
                else:
                    waste_raw = min(leftover_before_waste, base_waste)

                wasted = _round_unit(waste_raw, spec.unit)
                wasted = min(wasted, available)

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

                cons_history.append(consumption)
                prev_closing = closing

                # Missing-day rate ~3% (keep last 4 days populated for approval/lag continuity)
                total_slots += 1
                is_tail = day_idx >= (DEMO_DAYS - 4)
                if not is_tail and rng.random() < MISSING_DAY_RATE:
                    missing_count += 1
                    continue

                if is_spike:
                    spike_count += 1

                is_submitted = day_idx >= (DEMO_DAYS - SUBMITTED_TAIL_DAYS)
                staff_user = demo_s1 if (day_idx % 2 == 0) else demo_s2
                demo_entries_batch.append(
                    DailyEntry(
                        restaurant_id=demo_rest.id,
                        item_id=item.id,
                        entry_date=cur_date,
                        opening=opening,
                        delivered=delivered,
                        closing=closing,
                        wasted=wasted,
                        consumption=consumption,
                        status="submitted" if is_submitted else "approved",
                        entered_by=staff_user.id,
                        entered_by_role="staff",
                        approved_by=None if is_submitted else demo_mgr.id,
                        approved_at=None
                        if is_submitted
                        else datetime.combine(cur_date, datetime.max.time(), tzinfo=timezone.utc),
                    )
                )
                inserted_rows += 1
        db.bulk_save_objects(demo_entries_batch)
        db.flush()

        # Create second demo restaurant: Demo Smart Kitchen (sensor-equipped)
        smart_rest = Restaurant(
            owner_id=demo_owner.id,
            name="Demo Smart Kitchen",
            city=Config.DEMO_CITY,
            country_code=cc,
            lat=lat,
            lon=lon,
            timezone=tz,
            entry_mode="sensor",
        )
        db.add(smart_rest)
        db.flush()

        demo_mgr2 = User(
            name="Smart Kitchen Manager",
            email=Config.DEMO_MANAGER2_EMAIL.lower(),
            password_hash=hash_password(Config.DEMO_MANAGER2_PASSWORD),
            role="manager",
            created_by=demo_owner.id,
            is_active=True,
        )
        demo_s3 = User(
            name="Smart Kitchen Staff",
            email=Config.DEMO_STAFF3_EMAIL.lower(),
            password_hash=hash_password(Config.DEMO_STAFF3_PASSWORD),
            role="staff",
            created_by=demo_owner.id,
            is_active=True,
        )
        db.add_all([demo_mgr2, demo_s3])
        db.flush()
        db.add_all(
            [
                RestaurantMember(
                    user_id=demo_mgr2.id,
                    restaurant_id=smart_rest.id,
                    role="manager",
                    created_by=demo_owner.id,
                ),
                RestaurantMember(
                    user_id=demo_s3.id,
                    restaurant_id=smart_rest.id,
                    role="staff",
                    created_by=demo_owner.id,
                ),
            ]
        )

        smart_item_rows: list[tuple[Item, DemoItemSpec]] = []
        for spec in DEMO_ITEMS:
            it = Item(
                restaurant_id=smart_rest.id,
                name=spec.name,
                unit=spec.unit,
                shelf_life_days=spec.shelf_life_days,
                delivery_gap_days=spec.delivery_gap_days,
                cost_per_unit=spec.cost_per_unit,
                is_active=True,
            )
            db.add(it)
            smart_item_rows.append((it, spec))
        db.flush()
        ensure_demo_suppliers(db, smart_rest.id)

        raw_scale_token = (os.getenv("DEMO_SCALE_TOKEN") or Config.DEMO_SCALE_TOKEN or "").strip() or generate_device_token()
        db.add(
            Device(
                restaurant_id=smart_rest.id,
                device_code="SCALE-01",
                name="Main Prep Scale",
                token_hash=hash_device_token(raw_scale_token),
                is_active=True,
                created_by=demo_owner.id,
            )
        )

        # Mirror 200-day deterministic history onto Demo Smart Kitchen (scale source for kg items)
        manual_history = (
            db.query(DailyEntry)
            .filter(DailyEntry.restaurant_id == demo_rest.id)
            .all()
        )
        manual_item_id_to_name = {it.id: it.name for it, _ in item_rows}
        smart_items_by_name = {it.name: it for it, _ in smart_item_rows}
        smart_entries_batch: list[DailyEntry] = []
        for src_e in manual_history:
            iname = manual_item_id_to_name.get(src_e.item_id)
            tgt_item = smart_items_by_name.get(iname or "")
            if not tgt_item:
                continue
            src_flag = "scale" if tgt_item.unit == "kg" else "manual"
            smart_entries_batch.append(
                DailyEntry(
                    restaurant_id=smart_rest.id,
                    item_id=tgt_item.id,
                    entry_date=src_e.entry_date,
                    opening=src_e.opening,
                    delivered=src_e.delivered,
                    closing=src_e.closing,
                    wasted=src_e.wasted,
                    consumption=src_e.consumption,
                    status=src_e.status,
                    opening_source=src_flag,
                    closing_source=src_flag,
                    entered_by=demo_s3.id,
                    entered_by_role="staff",
                    approved_by=demo_mgr2.id if src_e.status == "approved" else None,
                    approved_at=src_e.approved_at,
                )
            )
        db.bulk_save_objects(smart_entries_batch)

        # Create Test Owner B with one empty restaurant for isolation & cold-start demo
        owner_b = User(
            name="Test Owner B",
            email="owner.b@smartstock.app",
            password_hash=hash_password(Config.DEMO_OWNER_PASSWORD),
            role="owner",
            is_active=True,
        )
        db.add(owner_b)
        db.flush()

        rest_b = Restaurant(
            owner_id=owner_b.id,
            name="Owner B Empty Kitchen",
            city="Mumbai",
            country_code="IN",
            lat=19.07283,
            lon=72.88261,
            timezone="Asia/Kolkata",
        )
        db.add(rest_b)
        db.flush()

        db.add(
            Item(
                restaurant_id=rest_b.id,
                name="Chicken",
                unit="kg",
                shelf_life_days=1,
                delivery_gap_days=1,
                cost_per_unit=250.0,
                is_active=True,
            )
        )

        db.commit()
        reset_postgres_sequences()
        return {
            "skipped": False,
            "demo_restaurant_id": demo_rest.id,
            "smart_restaurant_id": smart_rest.id,
            "owner_b_restaurant_id": rest_b.id,
            "total_slots": total_slots,
            "inserted_rows": inserted_rows,
            "missing_count": missing_count,
            "missing_rate": round(missing_count / total_slots, 4),
            "spike_count": spike_count,
            "spike_rate": round(spike_count / max(1, inserted_rows), 4),
        }
    finally:
        db.close()


if __name__ == "__main__":
    summary = seed_demo(skip_if_exists=False)
    print("Seed complete:", summary)
