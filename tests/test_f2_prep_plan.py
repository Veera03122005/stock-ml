"""Offline tests for Addendum F2: Today's prep plan."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from backend.db import SessionLocal
from backend.models import DailyEntry
from backend.routes import prep as prep_mod
from tests.conftest import auth_header


def _today_ist() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def test_prep_plan_formula_waste_cap_and_non_negative(client, world, monkeypatch):
    rid = world["restaurants"]["r1"]
    chicken_id = world["items"]["r1_chicken"]
    rice_id = world["items"]["r1_rice"]
    owner_h = auth_header(world["tokens"]["owner_a"])

    today = _today_ist()
    yesterday = today - timedelta(days=1)

    # Seed yesterday closing & today deliveries cleanly
    db = SessionLocal()
    try:
        for row in db.query(DailyEntry).filter(
            DailyEntry.restaurant_id == rid,
            DailyEntry.entry_date.in_([yesterday, today]),
        ).all():
            db.delete(row)
        db.commit()

        # Chicken: shelf_life_days == 1 (perishable -> yesterday closing ignored!), today delivered 10.0
        db.add(DailyEntry(
            restaurant_id=rid, item_id=chicken_id, entry_date=yesterday,
            opening=20.0, delivered=20.0, closing=8.0, wasted=1.0, consumption=31.0,
            status="approved", entered_by=1, entered_by_role="owner",
        ))
        db.add(DailyEntry(
            restaurant_id=rid, item_id=chicken_id, entry_date=today,
            opening=0.0, delivered=10.0, closing=0.0, wasted=0.0, consumption=10.0,
            status="submitted", entered_by=3, entered_by_role="manager",
        ))
        # Rice: shelf_life_days > 1 -> yesterday closing (6.0) + today delivery (4.0) = 10.0
        db.add(DailyEntry(
            restaurant_id=rid, item_id=rice_id, entry_date=yesterday,
            opening=12.0, delivered=10.0, closing=6.0, wasted=0.0, consumption=16.0,
            status="approved", entered_by=1, entered_by_role="owner",
        ))
        db.add(DailyEntry(
            restaurant_id=rid, item_id=rice_id, entry_date=today,
            opening=6.0, delivered=4.0, closing=0.0, wasted=0.0, consumption=10.0,
            status="submitted", entered_by=3, entered_by_role="manager",
        ))
        db.commit()
    finally:
        db.close()

    # Mock predictions so waste_adjust hits 30% cap cleanly & non-negative guard is exercised
    monkeypatch.setattr(
        prep_mod,
        "predict_for_restaurant",
        lambda db, restaurant, target_date, **kw: {
            "restaurant_id": restaurant.id,
            "target_date": target_date.isoformat(),
            "weather": {"temp_max": 29.0, "precipitation": 0.0, "heavy_rain": False},
            "holiday": {"is_holiday": False, "name": None, "type": "none", "verified": True, "days_to_next_holiday": 5},
            "predictions": [
                {
                    "item_id": chicken_id,
                    "item_name": "Chicken",
                    "unit": "kg",
                    "shelf_life_days": 1,
                    "model": "xgb_pooled",
                    "predicted_consumption": 40.0,
                    "predicted_waste": 25.0,  # > 30% of 40.0 (=12.0), so capped at 12.0
                    "message": None,
                },
                {
                    "item_id": rice_id,
                    "item_name": "Rice",
                    "unit": "kg",
                    "shelf_life_days": 30,
                    "model": "xgb_pooled",
                    "predicted_consumption": 0.0,
                    "predicted_waste": 5.0,  # prep never negative
                    "message": None,
                },
            ],
        },
    )

    resp = client.get(f"/api/restaurants/{rid}/prep-plan?date={today.isoformat()}", headers=owner_h)
    assert resp.status_code == 200, resp.get_json()
    items = {it["item_id"]: it for it in resp.get_json()["items"]}

    ch = items[chicken_id]
    assert ch["waste_adjust"] == 12.0  # capped at 30% of 40.0
    assert ch["prep_qty"] == 28.0      # 40 - 12
    assert ch["usable_stock"] == 10.0  # yesterday closing 8 ignored for perishable
    assert ch["shortfall"] == 18.0

    ri = items[rice_id]
    assert ri["prep_qty"] == 0.0       # never negative
    assert ri["usable_stock"] == 10.0  # yesterday closing 6 + today delivered 4
    assert ri["shortfall"] == 0.0


def test_prep_plan_staff_forbidden_and_new_restaurant_warmup(client, world):
    r1 = world["restaurants"]["r1"]
    staff_h = auth_header(world["tokens"]["staff1"])
    owner_h = auth_header(world["tokens"]["owner_a"])

    forbidden = client.get(f"/api/restaurants/{r1}/prep-plan", headers=staff_h)
    assert forbidden.status_code == 403

    r_resp = client.post(
        "/api/restaurants",
        headers=owner_h,
        json={
            "name": "Warmup Kitchen",
            "city": "Hyderabad",
            "country_code": "IN",
            "lat": 17.38,
            "lon": 78.45,
            "timezone": "Asia/Kolkata",
        },
    )
    assert r_resp.status_code == 201
    new_rid = r_resp.get_json()["restaurant"]["id"]
    assert client.post(
        f"/api/restaurants/{new_rid}/items",
        headers=owner_h,
        json={"name": "Chicken", "unit": "kg", "shelf_life_days": 1, "delivery_gap_days": 1, "cost_per_unit": 240.0},
    ).status_code == 201

    warmup = client.get(f"/api/restaurants/{new_rid}/prep-plan", headers=owner_h)
    assert warmup.status_code == 200, warmup.get_json()
    items = warmup.get_json()["items"]
    assert len(items) == 1
    assert items[0]["prep_qty"] is None
    assert "not enough data" in (items[0]["message"] or "").lower()


def test_prep_plan_neutral_when_delivery_not_entered_yet(client, world, monkeypatch):
    rid = world["restaurants"]["r1"]
    chicken_id = world["items"]["r1_chicken"]
    owner_h = auth_header(world["tokens"]["owner_a"])
    today = _today_ist()

    db = SessionLocal()
    try:
        db.query(DailyEntry).filter(
            DailyEntry.restaurant_id == rid,
            DailyEntry.entry_date == today,
        ).delete()
        db.commit()
    finally:
        db.close()

    monkeypatch.setattr(
        prep_mod,
        "predict_for_restaurant",
        lambda db, restaurant, target_date, **kw: {
            "weather": {"temp_max": 29.0, "precipitation": 0.0, "heavy_rain": False},
            "holiday": {"is_holiday": False, "name": None, "type": "none", "verified": True, "days_to_next_holiday": 5},
            "predictions": [
                {
                    "item_id": chicken_id,
                    "item_name": "Chicken",
                    "unit": "kg",
                    "shelf_life_days": 1,
                    "model": "xgb_pooled",
                    "predicted_consumption": 36.0,
                    "predicted_waste": 2.0,
                    "message": None,
                }
            ],
        },
    )

    before = client.get(f"/api/restaurants/{rid}/prep-plan?date={today.isoformat()}", headers=owner_h)
    assert before.status_code == 200
    item_before = before.get_json()["items"][0]
    assert item_before["delivery_not_entered"] is True
    assert item_before["shortfall"] is None
    assert item_before["shortfall_message"] == "Delivery not entered yet"

    # Once staff saves today's entry with low delivery (5 kg), shortfall shows numerically
    assert client.post(
        f"/api/restaurants/{rid}/entries",
        headers=owner_h,
        json={
            "entry_date": today.isoformat(),
            "entries": [{"item_id": chicken_id, "opening": 0.0, "delivered": 5.0, "closing": 0.0, "wasted": 0.0}],
        },
    ).status_code == 201

    after = client.get(f"/api/restaurants/{rid}/prep-plan?date={today.isoformat()}", headers=owner_h)
    assert after.status_code == 200
    item_after = after.get_json()["items"][0]
    assert item_after["delivery_not_entered"] is False
    assert item_after["shortfall"] == 29.0  # prep 34.0 - delivered 5.0
