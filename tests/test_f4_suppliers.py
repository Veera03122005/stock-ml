"""Offline tests for Addendum F4: Suppliers, order messages, and purchase orders."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from backend.db import SessionLocal
from backend.models import AuditLog, DailyEntry
from tests.conftest import auth_header


def _tomorrow_ist() -> str:
    return (datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1)).isoformat()


def test_supplier_rbac_item_assignment_and_price_free_messages(client, world):
    rid = world["restaurants"]["r1"]
    r2 = world["restaurants"]["r2"]
    chicken_id = world["items"]["r1_chicken"]
    rice_id = world["items"]["r1_rice"]
    owner_h = auth_header(world["tokens"]["owner_a"])
    manager_h = auth_header(world["tokens"]["mgr1"])
    staff_h = auth_header(world["tokens"]["staff1"])

    # Seed 8 approved days for Chicken and Rice so order engine suggests positive quantities
    db = SessionLocal()
    today = date.fromisoformat(world["today"])
    try:
        for offset in range(2, 10):
            d = today - timedelta(days=offset)
            for item_id in (chicken_id, rice_id):
                db.add(
                    DailyEntry(
                        restaurant_id=rid,
                        item_id=item_id,
                        entry_date=d,
                        opening=4.0,
                        delivered=30.0,
                        closing=2.0,
                        wasted=1.0,
                        consumption=31.0,
                        status="approved",
                        entered_by=world["users"]["staff1"],
                        entered_by_role="staff",
                        approved_by=world["users"]["mgr1"],
                    )
                )
        db.commit()
    finally:
        db.close()

    # Staff is forbidden everywhere
    assert client.get(f"/api/restaurants/{rid}/suppliers", headers=staff_h).status_code == 403
    assert client.get(f"/api/restaurants/{rid}/orders/messages", headers=staff_h).status_code == 403

    # Manager cannot create/update suppliers, but can read them
    assert client.post(
        f"/api/restaurants/{rid}/suppliers",
        headers=manager_h,
        json={"name": "Mgr Try", "phone": "999"},
    ).status_code == 403

    # Owner creates supplier & assigns Chicken to it (leaving Rice unassigned)
    s_resp = client.post(
        f"/api/restaurants/{rid}/suppliers",
        headers=owner_h,
        json={"name": "Fresh Poultry", "phone": "919876543210", "notes": "6am drop"},
    )
    assert s_resp.status_code == 201, s_resp.get_json()
    sid = s_resp.get_json()["supplier"]["id"]

    # Manager reads supplier list
    mgr_sups = client.get(f"/api/restaurants/{rid}/suppliers", headers=manager_h)
    assert mgr_sups.status_code == 200
    assert mgr_sups.get_json()["suppliers"][0]["name"] == "Fresh Poultry"

    # Owner edits supplier phone & whatsapp_phone with country code
    up_sup = client.put(
        f"/api/restaurants/{rid}/suppliers/{sid}",
        headers=owner_h,
        json={"phone": "+91 7093348727", "whatsapp_phone": "+91 7093348727"},
    )
    assert up_sup.status_code == 200
    assert up_sup.get_json()["supplier"]["phone"] == "+917093348727"
    assert up_sup.get_json()["supplier"]["whatsapp_phone"] == "+917093348727"

    # Assign Chicken to Fresh Poultry
    up_item = client.put(
        f"/api/restaurants/{rid}/items/{chicken_id}",
        headers=owner_h,
        json={"supplier_id": sid},
    )
    assert up_item.status_code == 200
    assert up_item.get_json()["item"]["supplier_id"] == sid
    assert up_item.get_json()["item"]["supplier_name"] == "Fresh Poultry"

    # Check order messages as Owner -> grouped cleanly, NO price/cost fields anywhere
    tomorrow = _tomorrow_ist()
    msgs = client.get(f"/api/restaurants/{rid}/orders/messages?date={tomorrow}", headers=owner_h)
    assert msgs.status_code == 200, msgs.get_json()
    body = msgs.get_json()
    raw_text = str(body)
    assert "₹" not in raw_text
    assert "cost_per_unit" not in raw_text
    assert "order_value" not in raw_text

    groups = body["groups"]
    names = [g["supplier_name"] for g in groups]
    assert "Fresh Poultry" in names
    assert "No supplier set" in names
    poultry_grp = next(g for g in groups if g["supplier_name"] == "Fresh Poultry")
    assert "Hi Fresh Poultry, order from" in poultry_grp["message"]
    assert "Chicken" in poultry_grp["message"]

    # Manager edits qty and sends purchase order via WhatsApp
    po_resp = client.post(
        f"/api/restaurants/{rid}/purchase-orders",
        headers=manager_h,
        json={
            "supplier_id": sid,
            "for_date": tomorrow,
            "channel": "whatsapp",
            "lines": [{"item_id": chicken_id, "item_name": "Chicken", "unit": "kg", "qty": 22.5}],
        },
    )
    assert po_resp.status_code == 201, po_resp.get_json()
    po = po_resp.get_json()["purchase_order"]
    assert po["channel"] == "whatsapp"
    assert po["lines"][0]["qty"] == 22.5

    # Verify listPurchaseOrders and audit log + cross-restaurant 403
    hist = client.get(f"/api/restaurants/{rid}/purchase-orders", headers=manager_h)
    assert hist.status_code == 200
    assert len(hist.get_json()["purchase_orders"]) == 1

    assert client.get(f"/api/restaurants/{r2}/purchase-orders", headers=manager_h).status_code == 403

    db = SessionLocal()
    try:
        audit = db.query(AuditLog).filter(AuditLog.restaurant_id == rid, AuditLog.action == "purchase_order_sent").first()
        assert audit is not None
    finally:
        db.close()


def test_purchase_order_idempotency_prevents_duplicate_records(client, world):
    rid = world["restaurants"]["r1"]
    chicken_id = world["items"]["r1_chicken"]
    manager_h = auth_header(world["tokens"]["mgr1"])
    tomorrow = (date.fromisoformat(world["today"]) + timedelta(days=1)).isoformat()

    payload = {
        "supplier_id": None,
        "for_date": tomorrow,
        "channel": "whatsapp",
        "idempotency_key": "idem-unique-po-1",
        "lines": [{"item_id": chicken_id, "item_name": "Chicken", "unit": "kg", "qty": 12.0}],
    }
    first = client.post(f"/api/restaurants/{rid}/purchase-orders", headers=manager_h, json=payload)
    assert first.status_code == 201
    po_id = first.get_json()["purchase_order"]["id"]

    second = client.post(f"/api/restaurants/{rid}/purchase-orders", headers=manager_h, json=payload)
    assert second.status_code == 200
    assert second.get_json().get("deduplicated") is True
    assert second.get_json()["purchase_order"]["id"] == po_id

    hist = client.get(f"/api/restaurants/{rid}/purchase-orders", headers=manager_h)
    assert hist.status_code == 200
    assert len(hist.get_json()["purchase_orders"]) == 1
