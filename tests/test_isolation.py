"""B1 Gate: Multi-tenant restaurant isolation, edit-lock, and cost redaction tests."""

from tests.conftest import auth_header


def test_owner_a_cannot_access_owner_b_restaurant_or_resources(client, world):
    owner_a_h = auth_header(world["tokens"]["owner_a"])
    r3 = world["restaurants"]["r3"]
    staff_b = world["users"]["staff_b"]
    mgr_b = world["users"]["mgr_b"]
    e3 = world["entries"]["r3_sub_today"]

    for method, path, body in [
        ("GET", f"/api/restaurants/{r3}", None),
        ("PUT", f"/api/restaurants/{r3}", {"name": "Hacked"}),
        ("GET", f"/api/restaurants/{r3}/items", None),
        ("POST", f"/api/restaurants/{r3}/items", {"name": "X", "unit": "kg", "shelf_life_days": 1, "delivery_gap_days": 1, "cost_per_unit": 1}),
        ("GET", f"/api/restaurants/{r3}/users", None),
        ("POST", f"/api/restaurants/{r3}/users", {"name": "X", "email": "x@x.com", "password": "Password123!", "role": "staff"}),
        ("GET", f"/api/restaurants/{r3}/entries", None),
        ("POST", f"/api/restaurants/{r3}/entries", {"entry_date": world["today"], "entries": []}),
        ("POST", f"/api/restaurants/{r3}/entries/approve", {"date": world["today"]}),
        ("GET", f"/api/restaurants/{r3}/predictions", None),
        ("GET", f"/api/restaurants/{r3}/orders", None),
        ("GET", f"/api/restaurants/{r3}/insights", None),
        ("GET", f"/api/restaurants/{r3}/reports/summary", None),
        ("GET", f"/api/restaurants/{r3}/audit", None),
        ("PATCH", f"/api/users/{staff_b}", {"is_active": False}),
        ("PATCH", f"/api/users/{mgr_b}", {"is_active": False}),
        ("PUT", f"/api/entries/{e3}", {"closing": 1.0}),
    ]:
        resp = client.open(path, method=method, headers=owner_a_h, json=body)
        assert resp.status_code == 403, f"Owner A accessed Owner B resource {method} {path}: {resp.status_code}"


def test_manager_in_restaurant_1_cannot_touch_restaurant_2_under_same_owner(client, world):
    mgr1_h = auth_header(world["tokens"]["mgr1"])
    r2 = world["restaurants"]["r2"]
    staff2 = world["users"]["staff2"]
    e2 = world["entries"]["r2_sub_today"]

    for method, path, body in [
        ("GET", f"/api/restaurants/{r2}", None),
        ("GET", f"/api/restaurants/{r2}/items", None),
        ("GET", f"/api/restaurants/{r2}/users", None),
        ("POST", f"/api/restaurants/{r2}/users", {"name": "Intruder", "email": "int@test.app", "password": "Password123!", "role": "staff"}),
        ("GET", f"/api/restaurants/{r2}/entries", None),
        ("POST", f"/api/restaurants/{r2}/entries", {"entry_date": world["today"], "entries": []}),
        ("POST", f"/api/restaurants/{r2}/entries/approve", {"date": world["today"]}),
        ("GET", f"/api/restaurants/{r2}/predictions", None),
        ("GET", f"/api/restaurants/{r2}/orders", None),
        ("GET", f"/api/restaurants/{r2}/insights", None),
        ("GET", f"/api/restaurants/{r2}/reports/summary", None),
        ("GET", f"/api/restaurants/{r2}/audit", None),
        ("PATCH", f"/api/users/{staff2}", {"is_active": False}),
        ("PUT", f"/api/entries/{e2}", {"closing": 1.0}),
    ]:
        resp = client.open(path, method=method, headers=mgr1_h, json=body)
        assert resp.status_code == 403, f"Mgr1 touched R2 {method} {path}: {resp.status_code}"


def test_staff_entry_isolation_and_edit_windows(client, world):
    staff1_h = auth_header(world["tokens"]["staff1"])
    r2 = world["restaurants"]["r2"]

    # Staff 1 cannot access R2
    assert client.get(f"/api/restaurants/{r2}/entries", headers=staff1_h).status_code == 403
    assert client.put(f"/api/entries/{world['entries']['r2_sub_today']}", headers=staff1_h, json={}).status_code == 403

    # Staff 1 cannot edit approved entry or yesterday's entry
    assert client.put(f"/api/entries/{world['entries']['r1_app_today']}", headers=staff1_h, json={}).status_code == 403
    assert client.put(f"/api/entries/{world['entries']['r1_sub_yesterday']}", headers=staff1_h, json={}).status_code == 403


def test_cost_fields_never_appear_for_manager(client, world):
    r1 = world["restaurants"]["r1"]
    owner_h = auth_header(world["tokens"]["owner_a"])
    mgr_h = auth_header(world["tokens"]["mgr1"])

    owner_items = client.get(f"/api/restaurants/{r1}/items", headers=owner_h).get_json()
    mgr_items = client.get(f"/api/restaurants/{r1}/items", headers=mgr_h).get_json()
    assert "cost_per_unit" in owner_items["items"][0]
    assert "cost_per_unit" not in mgr_items["items"][0]

    owner_orders = client.get(f"/api/restaurants/{r1}/orders", headers=owner_h).get_json()
    mgr_orders = client.get(f"/api/restaurants/{r1}/orders", headers=mgr_h).get_json()
    assert "total_order_value" in owner_orders
    assert "total_order_value" not in mgr_orders

    owner_report = client.get(f"/api/restaurants/{r1}/reports/summary", headers=owner_h).get_json()
    mgr_report = client.get(f"/api/restaurants/{r1}/reports/summary", headers=mgr_h).get_json()
    assert "food_cost" in owner_report["totals"]
    assert "food_cost" not in mgr_report["totals"]
    assert "waste_cost" not in mgr_report["totals"]


def test_deactivated_user_blocked_everywhere(client, world):
    owner_h = auth_header(world["tokens"]["owner_a"])
    staff1_id = world["users"]["staff1"]
    staff1_h = auth_header(world["tokens"]["staff1"])

    assert client.patch(f"/api/users/{staff1_id}", headers=owner_h, json={"is_active": False}).status_code == 200
    assert client.get("/api/me", headers=staff1_h).status_code == 403
    assert client.post("/api/auth/login", json={"email": "staff1@test.app", "password": "TestPass123!"}).status_code == 403
