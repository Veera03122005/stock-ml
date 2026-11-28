"""Offline tests for Addendum F3: Operational alerts."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from backend.db import SessionLocal
from backend.models import DailyEntry, Item, Prediction
from backend.routes import alerts as alerts_mod
from tests.conftest import auth_header


def _today_ist() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def test_all_alert_rules_trigger_on_fixtures_and_quiet_on_clean(client, world, monkeypatch):
    owner_h = auth_header(world["tokens"]["owner_a"])
    manager_h = auth_header(world["tokens"]["mgr1"])
    staff_h = auth_header(world["tokens"]["staff1"])

    # Staff is always 403
    r1 = world["restaurants"]["r1"]
    assert client.get(f"/api/restaurants/{r1}/alerts", headers=staff_h).status_code == 403

    # Create a clean restaurant with 2 items and clean 14 days of entries (zero alerts expected)
    cr = client.post(
        "/api/restaurants",
        headers=owner_h,
        json={
            "name": "Clean Kitchen",
            "city": "Hyderabad",
            "country_code": "IN",
            "lat": 17.38,
            "lon": 78.45,
            "timezone": "Asia/Kolkata",
        },
    )
    assert cr.status_code == 201
    rid = cr.get_json()["restaurant"]["id"]

    it1 = client.post(
        f"/api/restaurants/{rid}/items",
        headers=owner_h,
        json={"name": "Chicken", "unit": "kg", "shelf_life_days": 1, "delivery_gap_days": 1, "cost_per_unit": 240.0},
    ).get_json()["item"]["id"]
    it2 = client.post(
        f"/api/restaurants/{rid}/items",
        headers=owner_h,
        json={"name": "Oil", "unit": "L", "shelf_life_days": 30, "delivery_gap_days": 3, "cost_per_unit": 150.0},
    ).get_json()["item"]["id"]

    today = _today_ist()
    db = SessionLocal()
    try:
        # 14 clean prior days + clean today deliveries (well-stocked, matching opening, low waste ratio, low WAPE)
        for d_off in range(14, 0, -1):
            ed = today - timedelta(days=d_off)
            for item_id, qty in ((it1, 10.0), (it2, 10.0)):
                db.add(DailyEntry(
                    restaurant_id=rid, item_id=item_id, entry_date=ed,
                    opening=20.0, delivered=20.0, closing=29.5, wasted=0.5, consumption=10.0,
                    status="approved", entered_by=1, entered_by_role="owner",
                ))
                db.add(Prediction(
                    restaurant_id=rid, item_id=item_id, target_date=ed,
                    kind="consumption", value=qty, model="xgb_pooled",
                ))
        db.add(DailyEntry(
            restaurant_id=rid, item_id=it1, entry_date=today,
            opening=29.5, delivered=15.0, closing=0.0, wasted=0.0, consumption=44.5,
            status="submitted", entered_by=1, entered_by_role="owner",
        ))
        db.add(DailyEntry(
            restaurant_id=rid, item_id=it2, entry_date=today,
            opening=29.5, delivered=5.0, closing=0.0, wasted=0.0, consumption=34.5,
            status="submitted", entered_by=1, entered_by_role="owner",
        ))
        db.commit()
    finally:
        db.close()

    monkeypatch.setattr(
        alerts_mod,
        "predict_for_restaurant",
        lambda db, restaurant, target_date, **kw: {
            "predictions": [
                {"item_id": it1, "predicted_consumption": 10.0},
                {"item_id": it2, "predicted_consumption": 10.0},
            ]
        },
    )

    clean_resp = client.get(f"/api/restaurants/{rid}/alerts?date={today.isoformat()}", headers=owner_h)
    assert clean_resp.status_code == 200
    assert clean_resp.get_json()["alerts"] == []

    # Now mutate DB fixtures to trigger ALL 7 alert rules simultaneously
    db = SessionLocal()
    try:
        # 1) stockout_risk on it1: reduce today delivery from 15 to 2 (< 60% of 10.0)
        # 6) opening_mismatch on it1: change opening from 29.5 to 5.0 (>5% vs 29.5)
        e1_today = db.query(DailyEntry).filter(
            DailyEntry.restaurant_id == rid, DailyEntry.item_id == it1, DailyEntry.entry_date == today
        ).first()
        e1_today.delivered = 2.0
        e1_today.opening = 5.0

        # 2) shortfall_after_delivery on it2 (delivery_gap_days=3 => 30 L needed): reduce yesterday closing to 1 & today deliv to 1
        e2_yest = db.query(DailyEntry).filter(
            DailyEntry.restaurant_id == rid, DailyEntry.item_id == it2, DailyEntry.entry_date == today - timedelta(days=1)
        ).first()
        # Delete it2 yesterday to also trigger 4) missing_entry! And reduce delivery to 1 for shortfall
        db.delete(e2_yest)
        e2_today = db.query(DailyEntry).filter(
            DailyEntry.restaurant_id == rid, DailyEntry.item_id == it2, DailyEntry.entry_date == today
        ).first()
        e2_today.delivered = 1.0

        # 3) waste_trend on it1: bump wasted on last 7 days ending yesterday from 0.5 -> 5.0 (>=30% ratio jump)
        for d_off in range(1, 8):
            e_old = db.query(DailyEntry).filter(
                DailyEntry.restaurant_id == rid,
                DailyEntry.item_id == it1,
                DailyEntry.entry_date == today - timedelta(days=d_off),
            ).first()
            e_old.wasted = 5.0

        # 5) pending_approvals older than 1 day: mark entry from 3 days ago as 'submitted'
        e_stale = db.query(DailyEntry).filter(
            DailyEntry.restaurant_id == rid,
            DailyEntry.item_id == it1,
            DailyEntry.entry_date == today - timedelta(days=3),
        ).first()
        e_stale.status = "submitted"

        # 7) forecast_drift: set last 7 days Prediction value to 30.0 vs actual 10.0 (200% WAPE > 15%)
        for p in db.query(Prediction).filter(
            Prediction.restaurant_id == rid,
            Prediction.target_date >= today - timedelta(days=7),
        ).all():
            p.value = 30.0

        db.commit()
    finally:
        db.close()

    dirty_owner = client.get(f"/api/restaurants/{rid}/alerts?date={today.isoformat()}", headers=owner_h)
    assert dirty_owner.status_code == 200
    types = {a["type"] for a in dirty_owner.get_json()["alerts"]}
    assert {
        "stockout_risk",
        "shortfall_after_delivery",
        "waste_trend",
        "missing_entry",
        "pending_approvals",
        "opening_mismatch",
        "forecast_drift",
    }.issubset(types)

    # Owner sees cost_impact on waste & stockout alerts
    stockout_owner = next(a for a in dirty_owner.get_json()["alerts"] if a["type"] == "stockout_risk")
    assert "cost_impact" in stockout_owner and stockout_owner["cost_impact"] > 0

    # Dismiss missing_entry for owner_a only, verify manager on r1 or second owner check
    # Also verify Manager role on r1 sees NO cost_impact
    mgr_r1 = client.get(f"/api/restaurants/{r1}/alerts?date={today.isoformat()}", headers=manager_h)
    assert mgr_r1.status_code == 200
    for a in mgr_r1.get_json()["alerts"]:
        assert "cost_impact" not in a

    # Give r1 a backdated entry so stale pending approval / missing_entry exists on r1 for dismissal test
    db = SessionLocal()
    try:
        db.add(
            DailyEntry(
                restaurant_id=r1,
                item_id=world["items"]["r1_chicken"],
                entry_date=today - timedelta(days=3),
                opening=4.0,
                delivered=20.0,
                closing=4.0,
                wasted=0.0,
                consumption=20.0,
                status="submitted",
                entered_by=world["users"]["staff1"],
                entered_by_role="staff",
            )
        )
        db.commit()
    finally:
        db.close()

    # Dismiss test: add a second owner user / or compare owner_a dismissal against mgr1 on r1
    r1_alerts_before = client.get(f"/api/restaurants/{r1}/alerts?date={today.isoformat()}", headers=owner_h).get_json()["alerts"]
    assert len(r1_alerts_before) >= 1
    target_key = r1_alerts_before[0]["key"]

    dis = client.post(
        f"/api/restaurants/{r1}/alerts/{target_key}/dismiss?date={today.isoformat()}",
        headers=owner_h,
    )
    assert dis.status_code == 200

    after_owner = client.get(f"/api/restaurants/{r1}/alerts?date={today.isoformat()}", headers=owner_h).get_json()["alerts"]
    assert all(a["key"] != target_key for a in after_owner)

    # Manager still sees the alert dismissed by Owner (per-user dismissal!)
    after_mgr = client.get(f"/api/restaurants/{r1}/alerts?date={today.isoformat()}", headers=manager_h).get_json()["alerts"]
    assert any(a["key"] == target_key for a in after_mgr)


def test_delivery_not_entered_next_delivery_date_and_cache_invalidation(client, world, monkeypatch):
    owner_h = auth_header(world["tokens"]["owner_a"])

    cr = client.post(
        "/api/restaurants",
        headers=owner_h,
        json={
            "name": "Delivery Schedule Kitchen",
            "city": "Hyderabad",
            "country_code": "IN",
            "lat": 17.38,
            "lon": 78.45,
            "timezone": "Asia/Kolkata",
        },
    )
    assert cr.status_code == 201
    rid = cr.get_json()["restaurant"]["id"]

    # Item 1: Perishable Chicken (gap=1 -> delivery due today)
    ch_id = client.post(
        f"/api/restaurants/{rid}/items",
        headers=owner_h,
        json={"name": "Chicken", "unit": "kg", "shelf_life_days": 1, "delivery_gap_days": 1, "cost_per_unit": 240.0},
    ).get_json()["item"]["id"]
    # Item 2: Staple Rice (gap=5 -> delivered 3 days ago -> next delivery is today+2 => 2 days [today, tomorrow])
    ri_id = client.post(
        f"/api/restaurants/{rid}/items",
        headers=owner_h,
        json={"name": "Rice", "unit": "kg", "shelf_life_days": 30, "delivery_gap_days": 5, "cost_per_unit": 70.0},
    ).get_json()["item"]["id"]

    today = _today_ist()
    db = SessionLocal()
    try:
        for d_off in range(7, 0, -1):
            d = today - timedelta(days=d_off)
            # Rice delivered 3 days ago (today-3), yesterday closing = 22.0 (>= 2 days * 10 = 20, < 5 days * 10 = 50)
            ri_deliv = 50.0 if d_off == 3 else 0.0
            db.add(DailyEntry(
                restaurant_id=rid, item_id=ch_id, entry_date=d,
                opening=2.0, delivered=20.0, closing=2.0, wasted=0.0, consumption=20.0,
                status="approved", entered_by=1, entered_by_role="owner",
            ))
            db.add(DailyEntry(
                restaurant_id=rid, item_id=ri_id, entry_date=d,
                opening=22.0, delivered=ri_deliv, closing=22.0, wasted=0.0, consumption=10.0,
                status="approved", entered_by=1, entered_by_role="owner",
            ))
        db.commit()
    finally:
        db.close()

    monkeypatch.setattr(
        alerts_mod,
        "predict_for_restaurant",
        lambda db, restaurant, target_date, **kw: {
            "predictions": [
                {"item_id": ch_id, "item_name": "Chicken", "unit": "kg", "shelf_life_days": 1, "model": "ma7", "predicted_consumption": 20.0, "predicted_waste": 1.0},
                {"item_id": ri_id, "item_name": "Rice", "unit": "kg", "shelf_life_days": 30, "model": "ma7", "predicted_consumption": 10.0, "predicted_waste": 0.0},
            ]
        },
    )

    # 1. Before today's entry: Chicken has NO stockout_risk; instead single low alert "Today's delivery not entered yet"
    # Rice has 22 kg usable stock >= 2-day forecast up to next_delivery (20 kg) -> NO shortfall_after_delivery!
    before_resp = client.get(f"/api/restaurants/{rid}/alerts", headers=owner_h)
    assert before_resp.status_code == 200
    before_alerts = before_resp.get_json()["alerts"]
    assert not any(a["type"] == "stockout_risk" for a in before_alerts)
    assert not any(a["type"] == "shortfall_after_delivery" for a in before_alerts)
    dne = [a for a in before_alerts if a["type"] == "delivery_not_entered"]
    assert len(dne) == 1
    assert dne[0]["severity"] == "low"
    assert dne[0]["title"] == "Today's delivery not entered yet"
    assert "Chicken" in dne[0]["detail"]

    # Also warm prep-plan cache so we verify entry save invalidates it too
    assert client.get(f"/api/restaurants/{rid}/prep-plan", headers=owner_h).status_code == 200

    # 2. Save today's entry with low Chicken delivery (5 kg < 60% of 20) -> invalidates cache & fires stockout_risk!
    save_resp = client.post(
        f"/api/restaurants/{rid}/entries",
        headers=owner_h,
        json={
            "entry_date": today.isoformat(),
            "entries": [{"item_id": ch_id, "opening": 0.0, "delivered": 5.0, "closing": 1.0, "wasted": 0.0}],
        },
    )
    assert save_resp.status_code == 201

    after_alerts = client.get(f"/api/restaurants/{rid}/alerts", headers=owner_h).get_json()["alerts"]
    assert not any(a["type"] == "delivery_not_entered" for a in after_alerts)
    assert any(a["type"] == "stockout_risk" and a["item_id"] == ch_id for a in after_alerts)

    # 3. Verify shortfall_after_delivery DOES fire when usable stock < forecast until next scheduled delivery
    db = SessionLocal()
    try:
        ri_yest = db.query(DailyEntry).filter(
            DailyEntry.restaurant_id == rid,
            DailyEntry.item_id == ri_id,
            DailyEntry.entry_date == today - timedelta(days=1),
        ).first()
        ri_yest.closing = 15.0  # < 2-day forecast (20.0) up to next_delivery (today+2)
        db.commit()
    finally:
        db.close()

    after_short = client.get(f"/api/restaurants/{rid}/alerts", headers=owner_h).get_json()["alerts"]
    assert any(a["type"] == "shortfall_after_delivery" and a["item_id"] == ri_id for a in after_short)


def test_shortfall_severity_thresholds_and_creation_date_missing_entry(client, world, monkeypatch):
    owner_h = auth_header(world["tokens"]["owner_a"])
    cr = client.post(
        "/api/restaurants",
        headers=owner_h,
        json={
            "name": "Fresh Start Kitchen",
            "city": "Hyderabad",
            "country_code": "IN",
            "lat": 17.38,
            "lon": 78.45,
            "timezone": "Asia/Kolkata",
        },
    )
    assert cr.status_code == 201
    rid = cr.get_json()["restaurant"]["id"]
    ri_id = client.post(
        f"/api/restaurants/{rid}/items",
        headers=owner_h,
        json={"name": "Dal", "unit": "kg", "shelf_life_days": 30, "delivery_gap_days": 4, "cost_per_unit": 90.0},
    ).get_json()["item"]["id"]

    # Brand-new restaurant/item created today must NOT raise missing_entry for yesterday
    new_alerts = client.get(f"/api/restaurants/{rid}/alerts", headers=owner_h).get_json()["alerts"]
    assert not any(a["type"] == "missing_entry" for a in new_alerts)

    today = _today_ist()
    db = SessionLocal()
    try:
        # Delivered 2 days ago (gap=4 -> next delivery today+2 => 2 days until next)
        for off in range(1, 5):
            d = today - timedelta(days=off)
            db.add(
                DailyEntry(
                    restaurant_id=rid,
                    item_id=ri_id,
                    entry_date=d,
                    opening=100.0,
                    delivered=100.0 if off == 2 else 0.0,
                    closing=98.0,
                    wasted=0.0,
                    consumption=50.0,
                    status="approved",
                    entered_by=1,
                    entered_by_role="owner",
                )
            )
        db.commit()
    finally:
        db.close()

    monkeypatch.setattr(
        alerts_mod,
        "predict_for_restaurant",
        lambda db, restaurant, target_date, **kw: {
            "predictions": [
                {"item_id": ri_id, "item_name": "Dal", "unit": "kg", "shelf_life_days": 30, "model": "ma7", "predicted_consumption": 50.0, "predicted_waste": 0.0}
            ]
        },
    )

    # 1) <3% gap: usable 98 vs 100 (2% gap) -> ignored
    a1 = client.get(f"/api/restaurants/{rid}/alerts?date={today.isoformat()}", headers=owner_h).get_json()["alerts"]
    assert not any(a["type"] == "shortfall_after_delivery" for a in a1)

    # 2) 3-10% gap: usable 94 vs 100 (6% gap) -> medium severity
    db = SessionLocal()
    try:
        yest = db.query(DailyEntry).filter(
            DailyEntry.restaurant_id == rid, DailyEntry.item_id == ri_id, DailyEntry.entry_date == today - timedelta(days=1)
        ).first()
        yest.closing = 94.0
        db.commit()
    finally:
        db.close()
    a2 = client.get(f"/api/restaurants/{rid}/alerts?date={today.isoformat()}", headers=owner_h).get_json()["alerts"]
    sf2 = next(a for a in a2 if a["type"] == "shortfall_after_delivery")
    assert sf2["severity"] == "medium"

    # 3) >10% gap: usable 80 vs 100 (20% gap) -> high severity, unit rounded without ".0"
    db = SessionLocal()
    try:
        yest = db.query(DailyEntry).filter(
            DailyEntry.restaurant_id == rid, DailyEntry.item_id == ri_id, DailyEntry.entry_date == today - timedelta(days=1)
        ).first()
        yest.closing = 80.0
        db.commit()
    finally:
        db.close()
    a3 = client.get(f"/api/restaurants/{rid}/alerts?date={today.isoformat()}", headers=owner_h).get_json()["alerts"]
    sf3 = next(a for a in a3 if a["type"] == "shortfall_after_delivery")
    assert sf3["severity"] == "high"
    assert "80 kg" in sf3["detail"] and "100 kg" in sf3["detail"]
