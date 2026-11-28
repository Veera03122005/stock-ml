"""B2 tests: Restaurants (with geocode cache/disambiguation), Items CRUD, Users CRUD."""

from unittest.mock import patch
from backend.external import geocode as _geocode_mod
from tests.conftest import ORIGINAL_GEOCODE_CITY, auth_header


def test_geocode_and_restaurant_creation_with_cache_and_disambiguation(client, world, monkeypatch):
    monkeypatch.setattr(_geocode_mod, "geocode_city", ORIGINAL_GEOCODE_CITY)
    owner_h = auth_header(world["tokens"]["owner_a"])
    fake_api_resp = {
        "results": [
            {
                "name": "Hyderabad",
                "country_code": "IN",
                "admin1": "Telangana",
                "latitude": 17.38405,
                "longitude": 78.45636,
                "timezone": "Asia/Kolkata",
            },
            {
                "name": "Hyderabad",
                "country_code": "PK",
                "admin1": "Sindh",
                "latitude": 25.39242,
                "longitude": 68.37366,
                "timezone": "Asia/Karachi",
            },
        ]
    }

    with patch("backend.routes.restaurants.requests.get") as mock_get:
        mock_get.return_value.status_code = 200
        mock_get.return_value.raise_for_status = lambda: None
        mock_get.return_value.json = lambda: fake_api_resp

        # First call hits API and caches
        r1 = client.get("/api/geocode?city=Hyderabad", headers=owner_h)
        assert r1.status_code == 200
        assert len(r1.get_json()["results"]) == 2
        assert mock_get.call_count == 1

        # Second call hits DB external_cache (no additional HTTP call)
        r2 = client.get("/api/geocode?city=Hyderabad", headers=owner_h)
        assert r2.status_code == 200
        assert len(r2.get_json()["results"]) == 2
        assert mock_get.call_count == 1

        # Disambiguate returns 409 with candidates
        c_amb = client.post(
            "/api/restaurants",
            headers=owner_h,
            json={"name": "Ambiguous Kitchen", "city": "Hyderabad", "disambiguate": True},
        )
        assert c_amb.status_code == 409
        assert len(c_amb.get_json()["error"]["details"]["candidates"]) == 2

        # Auto-pick top match
        c_ok = client.post(
            "/api/restaurants",
            headers=owner_h,
            json={"name": "Auto Geocode Kitchen", "city": "Hyderabad"},
        )
        assert c_ok.status_code == 201
        rest = c_ok.get_json()["restaurant"]
        assert rest["lat"] == 17.38405
        assert rest["timezone"] == "Asia/Kolkata"


def test_items_crud_and_validation(client, world):
    r1 = world["restaurants"]["r1"]
    owner_h = auth_header(world["tokens"]["owner_a"])
    mgr_h = auth_header(world["tokens"]["mgr1"])

    bad = client.post(
        f"/api/restaurants/{r1}/items",
        headers=owner_h,
        json={"name": "Bad", "unit": "grams", "shelf_life_days": 1, "delivery_gap_days": 1, "cost_per_unit": 10},
    )
    assert bad.status_code == 400

    neg_cost = client.post(
        f"/api/restaurants/{r1}/items",
        headers=owner_h,
        json={"name": "BadCost", "unit": "kg", "shelf_life_days": 1, "delivery_gap_days": 1, "cost_per_unit": -5},
    )
    assert neg_cost.status_code == 400

    created = client.post(
        f"/api/restaurants/{r1}/items",
        headers=owner_h,
        json={"name": "Mutton", "unit": "kg", "shelf_life_days": 1, "delivery_gap_days": 1, "cost_per_unit": 700.0},
    )
    assert created.status_code == 201
    iid = created.get_json()["item"]["id"]

    # Deactivate item
    upd = client.put(
        f"/api/restaurants/{r1}/items/{iid}",
        headers=owner_h,
        json={"is_active": False, "cost_per_unit": 720.0},
    )
    assert upd.status_code == 200
    assert upd.get_json()["item"]["is_active"] is False

    # Excluded by default, included with include_inactive=true, cost omitted for manager
    active_list = client.get(f"/api/restaurants/{r1}/items", headers=mgr_h).get_json()["items"]
    assert all(i["id"] != iid for i in active_list)
    assert all("cost_per_unit" not in i for i in active_list)

    all_list = client.get(f"/api/restaurants/{r1}/items?include_inactive=true", headers=owner_h).get_json()["items"]
    assert any(i["id"] == iid and i["cost_per_unit"] == 720.0 for i in all_list)


def test_users_creation_hierarchy_and_patch(client, world):
    r1 = world["restaurants"]["r1"]
    r2 = world["restaurants"]["r2"]
    owner_h = auth_header(world["tokens"]["owner_a"])
    mgr1_h = auth_header(world["tokens"]["mgr1"])

    # Manager cannot create a manager -> 403
    assert client.post(
        f"/api/restaurants/{r1}/users",
        headers=mgr1_h,
        json={"name": "Bad Mgr", "email": "badmgr@test.app", "password": "Password123!", "role": "manager"},
    ).status_code == 403

    # Manager cannot create staff in restaurant 2 -> 403
    assert client.post(
        f"/api/restaurants/{r2}/users",
        headers=mgr1_h,
        json={"name": "Cross Staff", "email": "cross@test.app", "password": "Password123!", "role": "staff"},
    ).status_code == 403

    # Manager creates staff in own restaurant -> 201
    s_res = client.post(
        f"/api/restaurants/{r1}/users",
        headers=mgr1_h,
        json={"name": "Riya", "email": "riya@test.app", "password": "Password123!", "role": "staff"},
    )
    assert s_res.status_code == 201
    riya_id = s_res.get_json()["user"]["id"]

    # Duplicate email -> 409
    assert client.post(
        f"/api/restaurants/{r1}/users",
        headers=owner_h,
        json={"name": "Dup", "email": "riya@test.app", "password": "Password123!", "role": "staff"},
    ).status_code == 409

    # Manager list only returns staff, Owner list returns managers + staff
    mgr_users = client.get(f"/api/restaurants/{r1}/users", headers=mgr1_h).get_json()["users"]
    assert all(u["role"] == "staff" for u in mgr_users)
    owner_users = client.get(f"/api/restaurants/{r1}/users", headers=owner_h).get_json()["users"]
    assert any(u["role"] == "manager" for u in owner_users)

    # Manager can deactivate own staff, cannot patch manager
    assert client.patch(f"/api/users/{riya_id}", headers=mgr1_h, json={"is_active": False}).status_code == 200
    assert client.patch(f"/api/users/{world['users']['mgr1']}", headers=mgr1_h, json={"is_active": False}).status_code == 403
