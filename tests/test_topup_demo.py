"""Offline tests for idempotent demo top-up (backend/seed/topup.py)."""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from backend.config import Config
from backend.db import SessionLocal
from backend.models import DailyEntry, Item, Restaurant, RestaurantMember, Supplier, User
from backend.seed.topup import topup_demo_entries


def _today_ist() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def test_topup_fills_gap_idempotent_and_never_writes_today(app):
    today = _today_ist()
    yesterday = today - timedelta(days=1)

    db = SessionLocal()
    try:
        owner = User(
            name="Demo Owner",
            email=Config.DEMO_OWNER_EMAIL.lower(),
            password_hash="hash",
            role="owner",
            is_active=True,
        )
        mgr = User(
            name="Demo Manager",
            email=Config.DEMO_MANAGER_EMAIL.lower(),
            password_hash="hash",
            role="manager",
            is_active=True,
        )
        staff = User(
            name="Demo Staff 1",
            email=Config.DEMO_STAFF1_EMAIL.lower(),
            password_hash="hash",
            role="staff",
            is_active=True,
        )
        db.add_all([owner, mgr, staff])
        db.flush()

        rest = Restaurant(
            owner_id=owner.id,
            name="Demo Non-Veg Kitchen",
            city="Hyderabad",
            country_code="IN",
            lat=17.38405,
            lon=78.45636,
            timezone="Asia/Kolkata",
        )
        db.add(rest)
        db.flush()

        db.add_all(
            [
                RestaurantMember(user_id=mgr.id, restaurant_id=rest.id, role="manager", created_by=owner.id),
                RestaurantMember(user_id=staff.id, restaurant_id=rest.id, role="staff", created_by=owner.id),
            ]
        )

        item = Item(
            restaurant_id=rest.id,
            name="Chicken",
            unit="kg",
            shelf_life_days=1,
            delivery_gap_days=1,
            cost_per_unit=240.0,
            is_active=True,
        )
        db.add(item)
        db.flush()

        # Seed days [today-8 .. today-5], leaving a gap [today-4 .. yesterday] (4 days)
        for off in range(8, 4, -1):
            d = today - timedelta(days=off)
            db.add(
                DailyEntry(
                    restaurant_id=rest.id,
                    item_id=item.id,
                    entry_date=d,
                    opening=5.0,
                    delivered=35.0,
                    closing=4.0,
                    wasted=1.0,
                    consumption=35.0,
                    status="submitted",
                    entered_by=staff.id,
                    entered_by_role="staff",
                )
            )
        db.commit()
        rid = rest.id
    finally:
        db.close()

    # 1. First top-up fills gap [today-4 .. yesterday], leaves TODAY empty
    res1 = topup_demo_entries(reference_today=today)
    assert res1["inserted"] == 4

    db = SessionLocal()
    try:
        rows = (
            db.query(DailyEntry)
            .filter(DailyEntry.restaurant_id == rid)
            .order_by(DailyEntry.entry_date.asc())
            .all()
        )
        dates = [r.entry_date for r in rows]
        assert today not in dates
        assert yesterday in dates
        assert len(rows) == 8

        # Last 2 days (yesterday-1, yesterday) must be submitted; older days approved
        cutoff = yesterday - timedelta(days=1)
        for r in rows:
            expected_status = "submitted" if r.entry_date >= cutoff else "approved"
            assert r.status == expected_status
    finally:
        db.close()

    # 2. Immediate re-run adds 0 rows (idempotent)
    res2 = topup_demo_entries(reference_today=today)
    assert res2["inserted"] == 0

    # 3. Delete one middle day cleanly -> next top-up fills only that 1 gap day
    gap_day = today - timedelta(days=3)
    db = SessionLocal()
    try:
        db.query(DailyEntry).filter(
            DailyEntry.restaurant_id == rid,
            DailyEntry.entry_date == gap_day,
        ).delete()
        db.commit()
    finally:
        db.close()

    res3 = topup_demo_entries(reference_today=today)
    assert res3["inserted"] == 1
    assert res3["dates_filled"] == [gap_day.isoformat()]

    # Re-run once more adds 0 and TODAY remains empty
    res4 = topup_demo_entries(reference_today=today)
    assert res4["inserted"] == 0
    db = SessionLocal()
    try:
        assert db.query(DailyEntry).filter(DailyEntry.restaurant_id == rid, DailyEntry.entry_date == today).count() == 0
        sups = db.query(Supplier).filter(Supplier.restaurant_id == rid).all()
        assert len(sups) == 3
        ch = db.query(Item).filter(Item.restaurant_id == rid, Item.name == "Chicken").first()
        assert ch.supplier_id is not None
    finally:
        db.close()
