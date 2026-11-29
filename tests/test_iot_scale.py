"""Offline tests for SmartScale IoT integration (Part 1, Section 1.7)."""

from datetime import datetime, timedelta, timezone

from backend.db import SessionLocal
from backend.models import AuditLog, DailyEntry, Device, ScaleReading
from backend.routes import alerts as alerts_mod
from backend.routes import devices as devices_mod
from tests.conftest import auth_header


def _setup_sensor_world(client, world):
    owner_h = auth_header(world["tokens"]["owner_a"])
    cr = client.post(
        "/api/restaurants",
        headers=owner_h,
        json={
            "name": "Sensor Test Kitchen",
            "city": "Hyderabad",
            "country_code": "IN",
            "lat": 17.38,
            "lon": 78.45,
            "timezone": "Asia/Kolkata",
            "entry_mode": "sensor",
        },
    )
    assert cr.status_code == 201
    rid = cr.get_json()["restaurant"]["id"]
    assert cr.get_json()["restaurant"]["entry_mode"] == "sensor"

    kg_item = client.post(
        f"/api/restaurants/{rid}/items",
        headers=owner_h,
        json={"name": "Chicken", "unit": "kg", "shelf_life_days": 1, "delivery_gap_days": 1, "cost_per_unit": 240.0},
    ).get_json()["item"]
    egg_item = client.post(
        f"/api/restaurants/{rid}/items",
        headers=owner_h,
        json={"name": "Eggs", "unit": "pcs", "shelf_life_days": 7, "delivery_gap_days": 3, "cost_per_unit": 7.0},
    ).get_json()["item"]

    reg = client.post(
        f"/api/restaurants/{rid}/devices",
        headers=owner_h,
        json={"device_code": "SCALE-01", "name": "Prep Scale"},
    )
    assert reg.status_code == 201
    reg_body = reg.get_json()
    token = reg_body["token"]
    did = reg_body["device"]["id"]
    return owner_h, rid, did, token, kg_item["id"], egg_item["id"]


def test_device_token_auth_revocation_and_owner_only_token_visibility(client, world):
    owner_h, rid, did, token, _, _ = _setup_sensor_world(client, world)

    # List devices never returns raw token or token_hash
    lst = client.get(f"/api/restaurants/{rid}/devices", headers=owner_h)
    assert lst.status_code == 200
    dev_json = lst.get_json()["devices"][0]
    assert "token" not in dev_json
    assert "token_hash" not in dev_json

    # Missing or invalid token -> 401
    assert client.get("/api/iot/config").status_code == 401
    assert client.get("/api/iot/config", headers={"X-Device-Token": "bad-token"}).status_code == 401

    # Valid token returns only active kg items
    cfg = client.get("/api/iot/config", headers={"X-Device-Token": token})
    assert cfg.status_code == 200
    assert cfg.get_json()["device_code"] == "SCALE-01"
    assert [it["name"] for it in cfg.get_json()["items"]] == ["Chicken"]

    # Revoke token -> 401 immediately
    rev = client.patch(f"/api/restaurants/{rid}/devices/{did}", headers=owner_h, json={"is_active": False})
    assert rev.status_code == 200
    assert client.get("/api/iot/config", headers={"X-Device-Token": token}).status_code == 401


def test_iot_reading_validation_cross_restaurant_manual_mode_and_idempotency(client, world):
    owner_h, rid, did, token, kg_id, egg_id = _setup_sensor_world(client, world)
    r1 = world["restaurants"]["r1"]
    r1_chicken = world["items"]["r1_chicken"]
    iot_h = {"X-Device-Token": token}

    # Cross-restaurant item -> 400
    cross = client.post(
        "/api/iot/readings",
        headers=iot_h,
        json={"client_reading_id": "c1", "item_id": r1_chicken, "field": "closing", "weight_g": 1500, "stable": True},
    )
    assert cross.status_code == 400

    # Non-kg item -> 400
    non_kg = client.post(
        "/api/iot/readings",
        headers=iot_h,
        json={"client_reading_id": "c2", "item_id": egg_id, "field": "closing", "weight_g": 500, "stable": True},
    )
    assert non_kg.status_code == 400

    # Unstable reading -> 400
    unst = client.post(
        "/api/iot/readings",
        headers=iot_h,
        json={"client_reading_id": "c3", "item_id": kg_id, "field": "closing", "weight_g": 500, "stable": False},
    )
    assert unst.status_code == 400

    # Weight out of range -> 400
    over = client.post(
        "/api/iot/readings",
        headers=iot_h,
        json={"client_reading_id": "c4", "item_id": kg_id, "field": "closing", "weight_g": 10500, "stable": True},
    )
    assert over.status_code == 400
    zero_w = client.post(
        "/api/iot/readings",
        headers=iot_h,
        json={"client_reading_id": "c5", "item_id": kg_id, "field": "closing", "weight_g": 0, "stable": True},
    )
    assert zero_w.status_code == 400

    # Wrong field -> 400
    bad_field = client.post(
        "/api/iot/readings",
        headers=iot_h,
        json={"client_reading_id": "c6", "item_id": kg_id, "field": "wasted", "weight_g": 500, "stable": True},
    )
    assert bad_field.status_code == 400

    # Same client_reading_id twice -> 201 then 200 duplicate=True, one DB row
    ok1 = client.post(
        "/api/iot/readings",
        headers=iot_h,
        json={"client_reading_id": "SCALE-01-1", "item_id": kg_id, "field": "closing", "weight_g": 1500, "stable": True},
    )
    assert ok1.status_code == 201
    assert ok1.get_json()["reading"]["weight_kg"] == 1.5

    ok2 = client.post(
        "/api/iot/readings",
        headers=iot_h,
        json={"client_reading_id": "SCALE-01-1", "item_id": kg_id, "field": "closing", "weight_g": 1500, "stable": True},
    )
    assert ok2.status_code == 200
    assert ok2.get_json()["duplicate"] is True

    db = SessionLocal()
    try:
        cnt = db.query(ScaleReading).filter(ScaleReading.device_id == did).count()
        assert cnt == 1
        audit = db.query(AuditLog).filter(AuditLog.restaurant_id == rid, AuditLog.action == "scale_reading_received").first()
        assert audit is not None
    finally:
        db.close()

    # Manual restaurant cannot register device or ingest readings
    manual_reg = client.post(
        f"/api/restaurants/{r1}/devices",
        headers=owner_h,
        json={"device_code": "SCALE-99", "name": "Manual Blocked"},
    )
    assert manual_reg.status_code == 400

    # Flip sensor restaurant to manual -> new IoT reading refused
    assert client.put(f"/api/restaurants/{rid}", headers=owner_h, json={"entry_mode": "manual"}).status_code == 200
    refused = client.post(
        "/api/iot/readings",
        headers=iot_h,
        json={"client_reading_id": "SCALE-01-2", "item_id": kg_id, "field": "opening", "weight_g": 2000, "stable": True},
    )
    assert refused.status_code == 400


def test_iot_batch_mixed_rows_and_measured_at_bounds(client, world):
    _, rid, _, token, kg_id, egg_id = _setup_sensor_world(client, world)
    iot_h = {"X-Device-Token": token}
    now = datetime.now(timezone.utc)
    future_iso = (now + timedelta(minutes=10)).isoformat()
    stale_iso = (now - timedelta(hours=40)).isoformat()

    batch = client.post(
        "/api/iot/readings/batch",
        headers=iot_h,
        json={
            "readings": [
                {"client_reading_id": "b1", "item_id": kg_id, "field": "closing", "weight_g": 2250, "stable": True, "measured_at": future_iso},
                {"client_reading_id": "b2", "item_id": egg_id, "field": "closing", "weight_g": 500, "stable": True},
                {"client_reading_id": "b3", "item_id": kg_id, "field": "opening", "weight_g": 3100, "stable": True, "measured_at": stale_iso},
                {"client_reading_id": "b1", "item_id": kg_id, "field": "closing", "weight_g": 2250, "stable": True},
            ]
        },
    )
    assert batch.status_code == 200
    res = batch.get_json()["results"]
    assert res[0]["status"] == "created"
    assert res[0]["reading"]["measured_at"] is None  # future ignored -> received_at used
    assert res[1]["status"] == "error"
    assert res[2]["status"] == "created"
    assert res[2]["reading"]["measured_at"] is None  # >36h ignored -> received_at used
    assert res[3]["status"] == "duplicate"
    assert res[3]["duplicate"] is True


def test_use_scale_reading_save_and_manual_override_plus_alerts_and_heartbeat(client, world, monkeypatch):
    owner_h, rid, did, token, kg_id, _ = _setup_sensor_world(client, world)
    iot_h = {"X-Device-Token": token}
    today_str = world["today"]

    # Create a scale reading for today's closing = 2.00 kg
    sr_resp = client.post(
        "/api/iot/readings",
        headers=iot_h,
        json={"client_reading_id": "s1", "item_id": kg_id, "field": "closing", "weight_g": 2000, "stable": True},
    )
    assert sr_resp.status_code == 201
    sr_id = sr_resp.get_json()["reading"]["id"]

    # Simulate editing value by hand (2.50 != 2.00) while sending scale flag -> backend saves manual & reading stays pending!
    manual_override = client.post(
        f"/api/restaurants/{rid}/entries",
        headers=owner_h,
        json={
            "entry_date": today_str,
            "entries": [
                {
                    "item_id": kg_id,
                    "opening": 5.0,
                    "delivered": 10.0,
                    "closing": 2.5,
                    "wasted": 0.0,
                    "closing_source": "scale",
                    "closing_reading_id": sr_id,
                }
            ],
        },
    )
    assert manual_override.status_code == 201
    saved0 = manual_override.get_json()["entries"][0]
    assert saved0["closing_source"] == "manual"
    assert saved0["closing_reading_id"] is None

    # Mismatch alert fires (>5% between 2.5 manual and 2.0 pending scale reading)
    daytime_utc = datetime.now(timezone.utc).replace(hour=8, minute=30, second=0, microsecond=0)  # 14:00 IST
    monkeypatch.setattr(alerts_mod, "_now_utc", lambda: daytime_utc)

    # Make device heartbeat stale (>30 min ago) to verify device_offline alert fires
    db = SessionLocal()
    try:
        dev = db.query(Device).filter(Device.id == did).first()
        dev.last_seen_at = daytime_utc - timedelta(minutes=45)
        sr_row = db.query(ScaleReading).filter(ScaleReading.id == sr_id).first()
        assert sr_row.status == "pending"
        sr_row.received_at = daytime_utc - timedelta(hours=7)
        db.commit()
    finally:
        db.close()

    al_before = client.get(f"/api/restaurants/{rid}/alerts?date={daytime_utc.date().isoformat()}", headers=owner_h).get_json()["alerts"]
    al_types = {a["type"] for a in al_before}
    assert "device_offline" in al_types
    assert "readings_not_used" in al_types

    # Restore now_utc so target_date matches entry_date for mismatch check
    monkeypatch.setattr(alerts_mod, "_now_utc", lambda: datetime.now(timezone.utc))
    al_today = client.get(f"/api/restaurants/{rid}/alerts?date={today_str}", headers=owner_h).get_json()["alerts"]
    assert any(a["type"] == "scale_manual_mismatch" and a["item_id"] == kg_id for a in al_today)

    # Heartbeat clears device_offline & updates device telemetry
    hb = client.post(
        "/api/iot/heartbeat",
        headers=iot_h,
        json={"fw_version": "1.2.3", "rssi": -54, "ip": "192.168.1.77", "queued_count": 2},
    )
    assert hb.status_code == 200
    devs = client.get(f"/api/restaurants/{rid}/devices", headers=owner_h).get_json()["devices"]
    assert devs[0]["online"] is True
    assert devs[0]["fw_version"] == "1.2.3"
    assert devs[0]["rssi"] == -54
    assert devs[0]["queued_count"] == 2

    # Now actually "Use" the pending scale reading (exact 2.00 kg) -> closing_source='scale', reading marked 'used'
    used_save = client.post(
        f"/api/restaurants/{rid}/entries",
        headers=owner_h,
        json={
            "entry_date": today_str,
            "entries": [
                {
                    "item_id": kg_id,
                    "opening": 5.0,
                    "delivered": 10.0,
                    "closing": 2.0,
                    "wasted": 0.0,
                    "closing_source": "scale",
                    "closing_reading_id": sr_id,
                }
            ],
        },
    )
    assert used_save.status_code == 201
    e_used = used_save.get_json()["entries"][0]
    assert e_used["closing_source"] == "scale"
    assert e_used["closing_reading_id"] == sr_id

    pending_after = client.get(f"/api/restaurants/{rid}/scale-readings?date={today_str}&status=pending", headers=owner_h)
    assert pending_after.get_json()["readings"] == []

    rep = client.get(f"/api/restaurants/{rid}/reports/summary", headers=owner_h).get_json()
    assert rep["sensor"]["devices_total"] == 1
    assert rep["sensor"]["devices_online"] == 1
    assert rep["sensor"]["readings_today"] >= 1
    assert rep["sensor"]["scale_coverage_pct"] == 50.0  # closing=scale, opening=manual

    # Verify rate limit resets cleanly afterwards
    devices_mod._DEVICE_RATE_BUCKETS.clear()


def test_secrets_h_snippet_never_contains_localhost(client, world, monkeypatch):
    owner_h, rid, _, _, _, _ = _setup_sensor_world(client, world)

    # 1) Default fallback (even if env has localhost or empty PUBLIC_DEVICE_URL) must never contain localhost / 127.0.0.1
    monkeypatch.setenv("PUBLIC_DEVICE_URL", "http://localhost:5000")
    reg1 = client.post(
        f"/api/restaurants/{rid}/devices",
        headers=owner_h,
        json={"device_code": "SCALE-02", "name": "Sec Scale"},
    )
    assert reg1.status_code == 201
    b1 = reg1.get_json()
    assert "localhost" not in b1["public_device_url"].lower()
    assert "127.0.0.1" not in b1["public_device_url"]
    assert "localhost" not in b1["secrets_h"].lower()
    assert "127.0.0.1" not in b1["secrets_h"]

    # 2) Explicit PUBLIC_DEVICE_URL env var is honored cleanly
    monkeypatch.setenv("PUBLIC_DEVICE_URL", "https://smartstock-ai.onrender.com")
    lst = client.get(f"/api/restaurants/{rid}/devices", headers=owner_h)
    assert lst.status_code == 200
    assert lst.get_json()["public_device_url"] == "https://smartstock-ai.onrender.com"

    rot = client.post(f"/api/restaurants/{rid}/devices/{b1['device']['id']}/rotate-token", headers=owner_h)
    assert rot.status_code == 200
    assert '#define SMARTSTOCK_URL   "https://smartstock-ai.onrender.com"' in rot.get_json()["secrets_h"]


def test_device_offline_threshold_shared_between_devices_page_and_alert(client, world, monkeypatch):
    owner_h, rid, did, _, _, _ = _setup_sensor_world(client, world)
    monkeypatch.setenv("DEVICE_OFFLINE_MINUTES", "15")

    daytime_utc = datetime.now(timezone.utc).replace(hour=8, minute=30, second=0, microsecond=0)  # 14:00 IST
    monkeypatch.setattr(alerts_mod, "_now_utc", lambda: daytime_utc)

    # 10 min ago (< 15 min) -> Devices page reports online=True, NO device_offline alert
    db = SessionLocal()
    try:
        dev = db.query(Device).filter(Device.id == did).first()
        dev.last_seen_at = datetime.now(timezone.utc) - timedelta(minutes=10)
        db.commit()
    finally:
        db.close()

    devs_ok = client.get(f"/api/restaurants/{rid}/devices", headers=owner_h).get_json()
    assert devs_ok["offline_minutes"] == 15
    assert devs_ok["devices"][0]["online"] is True

    # Sync last_seen_at to daytime_utc - 10 min for alert check too
    db = SessionLocal()
    try:
        dev = db.query(Device).filter(Device.id == did).first()
        dev.last_seen_at = daytime_utc - timedelta(minutes=10)
        db.commit()
    finally:
        db.close()
    al_ok = client.get(f"/api/restaurants/{rid}/alerts?date={daytime_utc.date().isoformat()}", headers=owner_h).get_json()["alerts"]
    assert not any(a["type"] == "device_offline" for a in al_ok)

    # 16 min ago (> 15 min, < 30 min!) -> proves BOTH use DEVICE_OFFLINE_MINUTES (15)
    db = SessionLocal()
    try:
        dev = db.query(Device).filter(Device.id == did).first()
        dev.last_seen_at = datetime.now(timezone.utc) - timedelta(minutes=16)
        db.commit()
    finally:
        db.close()
    devs_off = client.get(f"/api/restaurants/{rid}/devices", headers=owner_h).get_json()
    assert devs_off["devices"][0]["online"] is False

    db = SessionLocal()
    try:
        dev = db.query(Device).filter(Device.id == did).first()
        dev.last_seen_at = daytime_utc - timedelta(minutes=16)
        db.commit()
    finally:
        db.close()
    al_off = client.get(f"/api/restaurants/{rid}/alerts?date={daytime_utc.date().isoformat()}", headers=owner_h).get_json()["alerts"]
    assert any(a["type"] == "device_offline" and "15 minutes" in a["detail"] for a in al_off)
