"""B4 tests: Predictions (cold-start & ma7), orders (cost redaction), and reports summary."""

from datetime import date, timedelta
from backend.db import SessionLocal
from backend.models import DailyEntry, Item, Restaurant
from tests.conftest import auth_header


def test_new_restaurant_shows_not_enough_data_yet(client, world):
    owner_h = auth_header(world["tokens"]["owner_a"])
    # Create a brand-new restaurant with 1 item and 0 entries
    r_resp = client.post(
        "/api/restaurants",
        headers=owner_h,
        json={
            "name": "Cold Start Kitchen",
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

    preds = client.get(f"/api/restaurants/{new_rid}/predictions", headers=owner_h)
    assert preds.status_code == 200
    body = preds.get_json()
    assert len(body["predictions"]) == 1
    assert body["predictions"][0]["model"] == "none"
    assert body["predictions"][0]["message"] == "Not enough data yet"
    assert body["predictions"][0]["predicted_consumption"] is None


def test_predictions_orders_and_reports_with_cost_redaction(client, world):
    r1 = world["restaurants"]["r1"]
    chicken_id = world["items"]["r1_chicken"]
    owner_h = auth_header(world["tokens"]["owner_a"])
    mgr_h = auth_header(world["tokens"]["mgr1"])

    # Seed 8 approved days for chicken so it reaches ma7 tier
    db = SessionLocal()
    today = date.fromisoformat(world["today"])
    for offset in range(2, 10):
        d = today - timedelta(days=offset)
        db.add(
            DailyEntry(
                restaurant_id=r1,
                item_id=chicken_id,
                entry_date=d,
                opening=4.0,
                delivered=40.0,
                closing=4.0,
                wasted=2.0,
                consumption=38.0,
                status="approved",
                entered_by=world["users"]["staff1"],
                entered_by_role="staff",
                approved_by=world["users"]["mgr1"],
            )
        )
    db.commit()
    db.close()

    tomorrow = (today + timedelta(days=1)).isoformat()

    # Predictions
    pred_resp = client.get(f"/api/restaurants/{r1}/predictions?date={tomorrow}", headers=mgr_h)
    assert pred_resp.status_code == 200
    pred_body = pred_resp.get_json()
    assert pred_body["has_pending_today"] is True
    chicken_pred = next(p for p in pred_body["predictions"] if p["item_id"] == chicken_id)
    assert chicken_pred["model"] == "ma7"
    assert chicken_pred["predicted_consumption"] == round((6 * 38.0 + 40.0) / 7, 1)
    assert chicken_pred["predicted_waste"] == round((6 * 2.0 + 1.0) / 7, 1)

    # Orders: Owner sees cost fields, Manager does NOT
    owner_orders = client.get(f"/api/restaurants/{r1}/orders?date={tomorrow}", headers=owner_h).get_json()
    mgr_orders = client.get(f"/api/restaurants/{r1}/orders?date={tomorrow}", headers=mgr_h).get_json()
    assert "total_order_value" in owner_orders
    assert owner_orders["total_order_value"] > 0
    assert "cost_per_unit" in owner_orders["orders"][0]
    assert "order_value" in owner_orders["orders"][0]

    assert "total_order_value" not in mgr_orders
    for o in mgr_orders["orders"]:
        assert "cost_per_unit" not in o
        assert "order_value" not in o

    # Reports summary: Owner sees food_cost & waste_cost, Manager does NOT
    owner_rep = client.get(f"/api/restaurants/{r1}/reports/summary", headers=owner_h).get_json()
    mgr_rep = client.get(f"/api/restaurants/{r1}/reports/summary", headers=mgr_h).get_json()
    assert owner_rep["totals"]["consumption_qty"] > 0
    assert owner_rep["totals"]["food_cost"] > 0
    assert owner_rep["totals"]["waste_cost"] > 0
    assert "food_cost" not in mgr_rep["totals"]
    assert "waste_cost" not in mgr_rep["totals"]
    for item_row in mgr_rep["by_item"]:
        assert "food_cost" not in item_row
        assert "waste_cost" not in item_row
    for day_row in mgr_rep["daily_trend"]:
        assert "food_cost" not in day_row
        assert "waste_cost" not in day_row
