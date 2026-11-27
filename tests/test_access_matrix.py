"""B1 Gate: Role x Route access matrix tests for every endpoint in API_CONTRACT.md."""

from tests.conftest import auth_header


COST_FIELDS = {"cost_per_unit", "order_value", "total_order_value", "food_cost", "waste_cost", "total_cost"}


def _contains_any_cost_key(obj) -> bool:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in COST_FIELDS or _contains_any_cost_key(v):
                return True
    elif isinstance(obj, list):
        return any(_contains_any_cost_key(x) for x in obj)
    return False


def test_access_matrix_public_and_auth_routes(client, world):
    # Health is public
    assert client.get("/api/health").status_code == 200

    # Register creates owner only
    reg = client.post(
        "/api/auth/register",
        json={"name": "New Owner", "email": "new.owner@test.app", "password": "Password123!"},
    )
    assert reg.status_code == 201
    assert reg.get_json()["user"]["role"] == "owner"

    # Login
    login = client.post(
        "/api/auth/login",
        json={"email": "mgr1@test.app", "password": "TestPass123!"},
    )
    assert login.status_code == 200
    assert login.get_json()["user"]["role"] == "manager"

    # /api/me
    assert client.get("/api/me").status_code == 401
    for role_key in ("owner_a", "mgr1", "staff1"):
        headers = auth_header(world["tokens"][role_key])
        assert client.get("/api/me", headers=headers).status_code == 200
        assert client.patch("/api/me", headers=headers, json={"name": f"Updated {role_key}"}).status_code == 200


def test_access_matrix_restaurant_scoped_routes(client, world):
    r1 = world["restaurants"]["r1"]
    iid = world["items"]["r1_chicken"]
    staff1_id = world["users"]["staff1"]
    mgr1_id = world["users"]["mgr1"]
    e_sub_today = world["entries"]["r1_sub_today"]

    owner_h = auth_header(world["tokens"]["owner_a"])
    mgr_h = auth_header(world["tokens"]["mgr1"])
    staff_h = auth_header(world["tokens"]["staff1"])

    # (method, path, payload, expected: (unauth, owner, manager, staff))
    matrix = [
        ("GET", "/api/geocode?city=Hyderabad", None, (401, 200, 403, 403)),
        ("GET", "/api/restaurants", None, (401, 200, 403, 403)),
        ("POST", "/api/restaurants", {"name": "New Kitchen", "city": "Pune"}, (401, 201, 403, 403)),
        ("GET", f"/api/restaurants/{r1}", None, (401, 200, 200, 403)),
        ("PUT", f"/api/restaurants/{r1}", {"name": "Renamed Kitchen"}, (401, 200, 403, 403)),
        ("GET", f"/api/restaurants/{r1}/items", None, (401, 200, 200, 403)),
        ("POST", f"/api/restaurants/{r1}/items", {"name": "Prawns", "unit": "kg", "shelf_life_days": 1, "delivery_gap_days": 1, "cost_per_unit": 500.0}, (401, 201, 403, 403)),
        ("PUT", f"/api/restaurants/{r1}/items/{iid}", {"cost_per_unit": 250.0}, (401, 200, 403, 403)),
        ("GET", f"/api/restaurants/{r1}/users", None, (401, 200, 200, 403)),
        ("PATCH", f"/api/users/{mgr1_id}", {"is_active": True}, (401, 200, 403, 403)),
        ("PATCH", f"/api/users/{staff1_id}", {"is_active": True}, (401, 200, 200, 403)),
        ("GET", f"/api/restaurants/{r1}/entries", None, (401, 200, 200, 200)),
        ("POST", f"/api/restaurants/{r1}/entries", {"entry_date": world["today"], "entries": []}, (401, 201, 201, 201)),
        ("PUT", f"/api/entries/{e_sub_today}", {"opening": 5.0, "delivered": 40.0, "closing": 4.0, "wasted": 1.0}, (401, 200, 200, 200)),
        ("POST", f"/api/restaurants/{r1}/entries/approve", {"date": world["today"]}, (401, 200, 200, 403)),
        ("GET", f"/api/restaurants/{r1}/predictions", None, (401, 200, 200, 403)),
        ("GET", f"/api/restaurants/{r1}/orders", None, (401, 200, 200, 403)),
        ("GET", f"/api/restaurants/{r1}/insights", None, (401, 200, 200, 403)),
        ("GET", f"/api/restaurants/{r1}/reports/summary", None, (401, 200, 200, 403)),
        ("GET", f"/api/restaurants/{r1}/audit", None, (401, 200, 200, 403)),
        ("GET", "/api/evaluation", None, (401, 200, 403, 403)),
        ("GET", "/api/evaluation/charts/missing.png", None, (401, 404, 403, 403)),
    ]

    for method, path, body, (exp_unauth, exp_owner, exp_mgr, exp_staff) in matrix:
        r_unauth = client.open(path, method=method, json=body)
        assert r_unauth.status_code == exp_unauth, f"unauth {method} {path}: got {r_unauth.status_code}"

        r_owner = client.open(path, method=method, headers=owner_h, json=body)
        assert r_owner.status_code == exp_owner, f"owner {method} {path}: got {r_owner.status_code}"

        r_mgr = client.open(path, method=method, headers=mgr_h, json=body)
        assert r_mgr.status_code == exp_mgr, f"mgr {method} {path}: got {r_mgr.status_code}"
        if r_mgr.status_code < 300:
            assert not _contains_any_cost_key(r_mgr.get_json()), f"Cost key leaked to manager on {method} {path}"

        r_staff = client.open(path, method=method, headers=staff_h, json=body)
        assert r_staff.status_code == exp_staff, f"staff {method} {path}: got {r_staff.status_code}"
        if r_staff.status_code < 300:
            assert not _contains_any_cost_key(r_staff.get_json()), f"Cost key leaked to staff on {method} {path}"


def test_access_matrix_user_creation_roles(client, world):
    r1 = world["restaurants"]["r1"]
    owner_h = auth_header(world["tokens"]["owner_a"])
    mgr_h = auth_header(world["tokens"]["mgr1"])
    staff_h = auth_header(world["tokens"]["staff1"])

    # Owner can create manager and staff
    assert client.post(
        f"/api/restaurants/{r1}/users",
        headers=owner_h,
        json={"name": "New Mgr", "email": "newmgr@test.app", "password": "Password123!", "role": "manager"},
    ).status_code == 201
    assert client.post(
        f"/api/restaurants/{r1}/users",
        headers=owner_h,
        json={"name": "New Staff A", "email": "newstaffa@test.app", "password": "Password123!", "role": "staff"},
    ).status_code == 201

    # Manager can create staff, CANNOT create manager
    assert client.post(
        f"/api/restaurants/{r1}/users",
        headers=mgr_h,
        json={"name": "Mgr Staff", "email": "mgrstaff@test.app", "password": "Password123!", "role": "staff"},
    ).status_code == 201
    assert client.post(
        f"/api/restaurants/{r1}/users",
        headers=mgr_h,
        json={"name": "Illegal Mgr", "email": "illegalmgr@test.app", "password": "Password123!", "role": "manager"},
    ).status_code == 403

    # Staff cannot create anyone
    assert client.post(
        f"/api/restaurants/{r1}/users",
        headers=staff_h,
        json={"name": "Illegal Staff", "email": "illegalstaff@test.app", "password": "Password123!", "role": "staff"},
    ).status_code == 403
