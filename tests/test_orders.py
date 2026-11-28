"""A4 Accept test: verify order engine math on 3 hand-calculated cases (waste excluded from order)."""

from backend.ml.orders import calculate_order_line


def test_case1_perishable_chicken_ignores_closing_and_predicted_waste():
    # need = 36.0 (predicted_wastes ignored so waste lowers prep advice, not orders)
    # safety = 0.84 * 4.0 * sqrt(1) = 3.36
    # usable_stock = 0.0 (shelf_life_days == 1)
    # raw = 39.36 -> round up to 0.5 kg step = 39.5
    line = calculate_order_line(
        item_id=1,
        item_name="Chicken",
        unit="kg",
        shelf_life_days=1,
        delivery_gap_days=1,
        cost_per_unit=240.0,
        forecast_consumptions=[36.0],
        predicted_wastes=[2.0],
        sigma_forecast=4.0,
        latest_closing=5.0,
    )
    assert line["cover_days"] == 1
    assert line["need"] == 36.0
    assert line["safety"] == 3.36
    assert line["usable_stock"] == 0.0
    assert line["order_qty"] == 39.5
    assert line["order_value"] == 9480.0

    # Raising predicted_wastes must NOT raise order_qty
    high_waste = calculate_order_line(
        item_id=1,
        item_name="Chicken",
        unit="kg",
        shelf_life_days=1,
        delivery_gap_days=1,
        cost_per_unit=240.0,
        forecast_consumptions=[36.0],
        predicted_wastes=[15.0],
        sigma_forecast=4.0,
        latest_closing=5.0,
    )
    assert high_waste["order_qty"] == line["order_qty"]


def test_case2_semiperishable_tomato_subtracts_expired_and_usable_stock():
    # need = 14.0 + 15.0 = 29.0
    # safety = 1.28 * 2.0 * sqrt(2) = 3.62
    # usable_stock = 12.0 - 2.0 = 10.0
    # raw = 29.0 + 3.62 - 10.0 = 22.62 -> round up to 0.5 kg step = 23.0
    line = calculate_order_line(
        item_id=8,
        item_name="Tomato",
        unit="kg",
        shelf_life_days=5,
        delivery_gap_days=2,
        cost_per_unit=38.0,
        forecast_consumptions=[14.0, 15.0],
        predicted_wastes=[0.6, 0.7],
        sigma_forecast=2.0,
        latest_closing=12.0,
        expired_stock=2.0,
    )
    assert line["cover_days"] == 2
    assert line["need"] == 29.0
    assert line["safety"] == 3.62
    assert line["usable_stock"] == 10.0
    assert line["order_qty"] == 23.0
    assert line["order_value"] == 874.0


def test_case3_staple_eggs_and_oil_unit_step_and_zero_clamp():
    # Eggs (pcs, step=1): need = 3*140 = 420.0, safety = 1.28*10*sqrt(3)=22.17
    # usable = 60.0 -> raw = 382.17 -> round up to 1 pc = 383.0
    eggs = calculate_order_line(
        item_id=4,
        item_name="Eggs",
        unit="pcs",
        shelf_life_days=7,
        delivery_gap_days=3,
        cost_per_unit=7.0,
        forecast_consumptions=[140.0, 140.0, 140.0],
        predicted_wastes=[4.2, 4.2, 4.2],
        sigma_forecast=10.0,
        latest_closing=60.0,
    )
    assert eggs["need"] == 420.0
    assert eggs["safety"] == 22.17
    assert eggs["usable_stock"] == 60.0
    assert eggs["order_qty"] == 383.0
    assert eggs["order_value"] == 2681.0

    # Oil (L) with excess stock clamps to 0.0
    oil = calculate_order_line(
        item_id=6,
        item_name="Cooking oil",
        unit="L",
        shelf_life_days=90,
        delivery_gap_days=7,
        cost_per_unit=145.0,
        forecast_consumptions=[9.0] * 7,
        predicted_wastes=[0.5] * 7,
        sigma_forecast=1.0,
        latest_closing=80.0,
    )
    assert oil["order_qty"] == 0.0
    assert oil["order_value"] == 0.0


def test_live_order_engine_loads_15x_per_item_z_policy(app, world):
    from datetime import date, timedelta
    from backend.db import SessionLocal
    from backend.ml.orders import generate_orders_for_restaurant, load_order_z_policy
    from backend.models import DailyEntry, Item, Restaurant

    policy = load_order_z_policy()
    assert policy["per_item_z"].get("chicken") == 0.5
    assert policy["per_item_z"].get("fish") == 0.0
    assert policy["per_item_z"].get("tomato") == 1.5
    assert policy["shelf_bucket_z"] == {"le_1": 0.5, "2_to_7": 1.39, "gt_7": 1.28}

    db = SessionLocal()
    try:
        r1 = world["restaurants"]["r1"]
        chicken_id = world["items"]["r1_chicken"]
        rest = db.query(Restaurant).filter(Restaurant.id == r1).first()
        today = date.fromisoformat(world["today"])
        # Ensure Chicken has varying approved consumption so sigma > 0
        for offset in range(2, 10):
            d = today - timedelta(days=offset)
            cons = 34.0 if offset % 2 == 0 else 38.0
            db.add(
                DailyEntry(
                    restaurant_id=r1,
                    item_id=chicken_id,
                    entry_date=d,
                    opening=4.0,
                    delivered=40.0,
                    closing=4.0,
                    wasted=1.0,
                    consumption=cons,
                    status="approved",
                    entered_by=world["users"]["staff1"],
                    entered_by_role="staff",
                    approved_by=world["users"]["mgr1"],
                )
            )
        db.commit()

        preds_tomorrow = today + timedelta(days=1)
        out = generate_orders_for_restaurant(db, rest, preds_tomorrow)
        chicken_order = next(o for o in out["orders"] if o["item_id"] == chicken_id)
        assert chicken_order["z_source"] == "item"
        # Verify safety uses z=0.5 (1.5x policy) rather than legacy 0.84 heuristic
        from backend.ml.forecast import predict_for_restaurant

        p_res = predict_for_restaurant(db, rest, preds_tomorrow, persist=False)
        sigma = next(p["_sigma"] for p in p_res["predictions"] if p["item_id"] == chicken_id)
        assert sigma > 0
        assert chicken_order["safety"] == round(0.5 * sigma, 2)

        # Renamed item ("Chicken breast", shelf 1) + unseen 2-7d item must use shelf_bucket_z, never 0.84
        breast = Item(
            restaurant_id=r1,
            name="Chicken breast",
            unit="kg",
            shelf_life_days=1,
            delivery_gap_days=1,
            cost_per_unit=300.0,
            is_active=True,
        )
        paneer = Item(
            restaurant_id=r1,
            name="Paneer",
            unit="kg",
            shelf_life_days=5,
            delivery_gap_days=2,
            cost_per_unit=350.0,
            is_active=True,
        )
        db.add_all([breast, paneer])
        db.flush()
        for idx_off, offset in enumerate(range(1, 10)):
            d = today - timedelta(days=offset)
            for it, base_c in ((breast, 20.0), (paneer, 12.0)):
                cons = base_c + (2.0 if idx_off % 2 == 0 else 0.0)
                db.add(
                    DailyEntry(
                        restaurant_id=r1,
                        item_id=it.id,
                        entry_date=d,
                        opening=2.0,
                        delivered=30.0,
                        closing=2.0,
                        wasted=0.5,
                        consumption=cons,
                        status="approved",
                        entered_by=world["users"]["staff1"],
                        entered_by_role="staff",
                        approved_by=world["users"]["mgr1"],
                    )
                )
        db.commit()

        out2 = generate_orders_for_restaurant(db, rest, preds_tomorrow)
        p_res2 = predict_for_restaurant(db, rest, preds_tomorrow, persist=False)
        b_order = next(o for o in out2["orders"] if o["item_id"] == breast.id)
        p_order = next(o for o in out2["orders"] if o["item_id"] == paneer.id)
        b_sigma = next(p["_sigma"] for p in p_res2["predictions"] if p["item_id"] == breast.id)
        p_sigma = next(p["_sigma"] for p in p_res2["predictions"] if p["item_id"] == paneer.id)

        assert b_order["z_source"] == "shelf_bucket"
        assert b_sigma > 0
        assert b_order["safety"] == round(0.5 * b_sigma, 2)
        assert b_order["safety"] != round(0.84 * b_sigma, 2)

        assert p_order["z_source"] == "shelf_bucket"
        assert p_sigma > 0
        assert p_order["safety"] == round(1.39 * (2 ** 0.5) * p_sigma, 2)
    finally:
        db.close()


def test_orders_use_submitted_entries_and_flag_pending_approval(client, world):
    from datetime import date, timedelta
    from backend.db import SessionLocal
    from backend.models import DailyEntry
    from tests.conftest import auth_header

    r1 = world["restaurants"]["r1"]
    rice_id = world["items"]["r1_rice"]
    owner_h = auth_header(world["tokens"]["owner_a"])
    today = date.fromisoformat(world["today"])
    yesterday = today - timedelta(days=1)
    tomorrow = today + timedelta(days=1)

    db = SessionLocal()
    try:
        db.query(DailyEntry).filter(
            DailyEntry.restaurant_id == r1,
            DailyEntry.item_id == rice_id,
            DailyEntry.entry_date == today,
        ).delete()
        # 8 approved days ending at today-3 (closing = 10), then 2 SUBMITTED days ending yesterday (closing = 42.5)
        for off in range(10, 2, -1):
            d = today - timedelta(days=off)
            db.add(DailyEntry(
                restaurant_id=r1, item_id=rice_id, entry_date=d,
                opening=10.0, delivered=25.0, closing=10.0, wasted=0.0, consumption=25.0,
                status="approved", entered_by=world["users"]["staff1"], entered_by_role="staff",
                approved_by=world["users"]["mgr1"],
            ))
        for d in (today - timedelta(days=2), yesterday):
            db.add(DailyEntry(
                restaurant_id=r1, item_id=rice_id, entry_date=d,
                opening=10.0, delivered=57.5, closing=42.5, wasted=0.0, consumption=25.0,
                status="submitted", entered_by=world["users"]["staff1"], entered_by_role="staff",
            ))
        db.commit()
    finally:
        db.close()

    # Orders for tomorrow & prep-plan for today must BOTH show usable_stock == 42.5 (from submitted entry!)
    orders_resp = client.get(f"/api/restaurants/{r1}/orders?date={tomorrow.isoformat()}", headers=owner_h)
    prep_resp = client.get(f"/api/restaurants/{r1}/prep-plan?date={today.isoformat()}", headers=owner_h)
    assert orders_resp.status_code == 200
    assert prep_resp.status_code == 200

    rice_order = next(o for o in orders_resp.get_json()["orders"] if o["item_id"] == rice_id)
    rice_prep = next(p for p in prep_resp.get_json()["items"] if p["item_id"] == rice_id)

    assert rice_order["usable_stock"] == 42.5
    assert rice_prep["usable_stock"] == 42.5
    assert rice_order["pending_approval"] is True
    assert "pending approval" in rice_order["reason"]

    # When today also has a submitted entry (closing = 50), tomorrow's order uses 50 and still flags pending approval
    db = SessionLocal()
    try:
        db.add(DailyEntry(
            restaurant_id=r1, item_id=rice_id, entry_date=today,
            opening=42.5, delivered=32.5, closing=50.0, wasted=0.0, consumption=25.0,
            status="submitted", entered_by=world["users"]["staff1"], entered_by_role="staff",
        ))
        db.commit()
    finally:
        db.close()

    orders_after = client.get(f"/api/restaurants/{r1}/orders?date={tomorrow.isoformat()}", headers=owner_h)
    rice_order_after = next(o for o in orders_after.get_json()["orders"] if o["item_id"] == rice_id)
    assert rice_order_after["usable_stock"] == 50
    assert rice_order_after["pending_approval"] is True
