"""B3 tests: Daily entries, consumption rules, warnings, approvals, corrections, and audit log."""

from datetime import date, timedelta
from backend.db import SessionLocal
from backend.models import AuditLog, EntryCorrection
from tests.conftest import auth_header


def test_bulk_save_computes_consumption_warns_mismatch_and_rejects_negative(client, world):
    r1 = world["restaurants"]["r1"]
    chicken_id = world["items"]["r1_chicken"]
    rice_id = world["items"]["r1_rice"]
    staff_h = auth_header(world["tokens"]["staff1"])

    # Negative consumption rejected (opening 5 + delivered 0 - closing 10 - wasted 0 = -5)
    neg = client.post(
        f"/api/restaurants/{r1}/entries",
        headers=staff_h,
        json={
            "entry_date": world["today"],
            "entries": [{"item_id": chicken_id, "opening": 5.0, "delivered": 0.0, "closing": 10.0, "wasted": 0.0}],
        },
    )
    assert neg.status_code == 400
    assert neg.get_json()["error"]["code"] == "NEGATIVE_CONSUMPTION"

    # Overwrite today's submitted chicken entry with >5% mismatch vs yesterday's closing (5.0 -> 3.0)
    ok = client.post(
        f"/api/restaurants/{r1}/entries",
        headers=staff_h,
        json={
            "entry_date": world["today"],
            "entries": [{"item_id": chicken_id, "opening": 3.0, "delivered": 42.0, "closing": 4.0, "wasted": 1.0}],
        },
    )
    assert ok.status_code == 201
    body = ok.get_json()
    assert body["entries"][0]["consumption"] == 40.0
    assert any(w["code"] == "OPENING_MISMATCH" for w in body["warnings"])

    # Overwrite an approved entry -> 409
    dup_app = client.post(
        f"/api/restaurants/{r1}/entries",
        headers=staff_h,
        json={
            "entry_date": world["today"],
            "entries": [{"item_id": rice_id, "opening": 20.0, "delivered": 0.0, "closing": 10.0, "wasted": 0.0}],
        },
    )
    assert dup_app.status_code == 409


def test_get_entries_returns_items_meta_and_filters_staff_to_own(client, world):
    r1 = world["restaurants"]["r1"]
    owner_h = auth_header(world["tokens"]["owner_a"])
    staff_h = auth_header(world["tokens"]["staff1"])
    chicken_id = world["items"]["r1_chicken"]

    # Owner posts an entry for tomorrow/new day; Staff shouldn't see Owner's entry
    future_date = (date.fromisoformat(world["today"]) + timedelta(days=1)).isoformat()
    assert client.post(
        f"/api/restaurants/{r1}/entries",
        headers=owner_h,
        json={
            "entry_date": future_date,
            "entries": [{"item_id": chicken_id, "opening": 4.0, "delivered": 20.0, "closing": 2.0, "wasted": 1.0}],
        },
    ).status_code == 201

    staff_get = client.get(f"/api/restaurants/{r1}/entries?date={future_date}", headers=staff_h).get_json()
    assert staff_get["entries"] == []
    assert len(staff_get["items_meta"]) == 2
    assert any(m["item_id"] == chicken_id and m["yesterday_closing"] == 4.0 for m in staff_get["items_meta"])


def test_staff_edit_restrictions_and_manager_approval_plus_correction_audit(client, world):
    r1 = world["restaurants"]["r1"]
    mgr_h = auth_header(world["tokens"]["mgr1"])
    staff_h = auth_header(world["tokens"]["staff1"])
    e_sub_today = world["entries"]["r1_sub_today"]
    e_sub_yest = world["entries"]["r1_sub_yesterday"]
    e_app = world["entries"]["r1_app_today"]

    # Staff can edit own submitted entry today
    edit_ok = client.put(
        f"/api/entries/{e_sub_today}",
        headers=staff_h,
        json={"opening": 5.0, "delivered": 40.0, "closing": 3.5, "wasted": 1.5},
    )
    assert edit_ok.status_code == 200
    assert edit_ok.get_json()["entry"]["consumption"] == 40.0

    # Staff cannot edit yesterday's entry -> 403
    assert client.put(f"/api/entries/{e_sub_yest}", headers=staff_h, json={"closing": 2.0}).status_code == 403

    # Staff cannot edit approved entry -> 403
    assert client.put(f"/api/entries/{e_app}", headers=staff_h, json={"closing": 40.0}).status_code == 403

    # Approve today's submitted entry
    app_resp = client.post(
        f"/api/restaurants/{r1}/entries/approve",
        headers=mgr_h,
        json={"entry_ids": [e_sub_today]},
    )
    assert app_resp.status_code == 200
    assert app_resp.get_json()["approved_count"] == 1

    # Now staff is blocked from editing e_sub_today -> 403
    assert client.put(f"/api/entries/{e_sub_today}", headers=staff_h, json={"closing": 3.0}).status_code == 403

    # Manager correcting approved entry without reason -> 400
    no_reason = client.put(f"/api/entries/{e_sub_today}", headers=mgr_h, json={"closing": 3.0})
    assert no_reason.status_code == 400

    # Manager correcting with reason -> 200, writes EntryCorrection + AuditLog
    with_reason = client.put(
        f"/api/entries/{e_sub_today}",
        headers=mgr_h,
        json={"closing": 3.0, "reason": "Reweighed leftover chicken"},
    )
    assert with_reason.status_code == 200
    assert with_reason.get_json()["entry"]["consumption"] == 40.5

    db = SessionLocal()
    corr = db.query(EntryCorrection).filter(EntryCorrection.entry_id == e_sub_today).all()
    assert len(corr) == 1
    assert corr[0].field == "closing"
    assert corr[0].old_value == 3.5
    assert corr[0].new_value == 3.0
    assert corr[0].reason == "Reweighed leftover chicken"
    db.close()

    audit = client.get(f"/api/restaurants/{r1}/audit", headers=mgr_h).get_json()["logs"]
    assert any(l["action"] == "entry_corrected" and l["entity_id"] == e_sub_today for l in audit)
    assert any(l["action"] == "entries_approved" for l in audit)


def test_staff_blocked_on_past_date_post_while_manager_allowed(client, world):
    r1 = world["restaurants"]["r1"]
    chicken_id = world["items"]["r1_chicken"]
    staff_h = auth_header(world["tokens"]["staff1"])
    mgr_h = auth_header(world["tokens"]["mgr1"])

    past_date = (date.fromisoformat(world["today"]) - timedelta(days=3)).isoformat()
    payload = {
        "entry_date": past_date,
        "entries": [{"item_id": chicken_id, "opening": 5.0, "delivered": 30.0, "closing": 4.0, "wasted": 1.0}],
    }

    # Staff creating a new past-date entry -> 403
    staff_resp = client.post(f"/api/restaurants/{r1}/entries", headers=staff_h, json=payload)
    assert staff_resp.status_code == 403

    # Staff overwriting yesterday's existing entry -> 403
    yest_resp = client.post(
        f"/api/restaurants/{r1}/entries",
        headers=staff_h,
        json={
            "entry_date": world["yesterday"],
            "entries": [{"item_id": chicken_id, "opening": 4.0, "delivered": 35.0, "closing": 5.0, "wasted": 1.0}],
        },
    )
    assert yest_resp.status_code == 403

    # Manager creating a past-date entry -> 201 Created (success)
    mgr_resp = client.post(f"/api/restaurants/{r1}/entries", headers=mgr_h, json=payload)
    assert mgr_resp.status_code == 201
    assert mgr_resp.get_json()["entries"][0]["consumption"] == 30.0


def test_daily_entry_saves_and_staff_edits_write_audit_logs_and_return_today(client, world):
    r1 = world["restaurants"]["r1"]
    chicken_id = world["items"]["r1_chicken"]
    staff_h = auth_header(world["tokens"]["staff1"])
    mgr_h = auth_header(world["tokens"]["mgr1"])

    get_resp = client.get(f"/api/restaurants/{r1}/entries?date={world['today']}", headers=staff_h)
    assert get_resp.status_code == 200
    assert get_resp.get_json()["today"] == world["today"]

    save_resp = client.post(
        f"/api/restaurants/{r1}/entries",
        headers=staff_h,
        json={
            "entry_date": world["today"],
            "entries": [{"item_id": chicken_id, "opening": 5.0, "delivered": 30.0, "closing": 4.0, "wasted": 1.0}],
        },
    )
    assert save_resp.status_code == 201
    entry_id = save_resp.get_json()["entries"][0]["id"]

    edit_resp = client.put(
        f"/api/entries/{entry_id}",
        headers=staff_h,
        json={"closing": 3.0, "wasted": 1.0},
    )
    assert edit_resp.status_code == 200

    audit_resp = client.get(f"/api/restaurants/{r1}/audit", headers=mgr_h)
    assert audit_resp.status_code == 200
    logs = audit_resp.get_json()["logs"]
    saved_logs = [l for l in logs if l["action"] == "entries_saved" and l["entity"] == "daily_entries"]
    assert len(saved_logs) >= 1
    assert saved_logs[0]["label"].startswith("Stock entries saved")
    assert saved_logs[0]["user_name"]
    updated_logs = [l for l in logs if l["action"] == "entry_updated" and l["entity_id"] == entry_id]
    assert len(updated_logs) >= 1
    assert updated_logs[0]["label"].startswith("Stock entry updated")
    assert updated_logs[0]["user_name"]
    assert updated_logs[0]["detail"]["changes"]["closing"] == {"old": 4.0, "new": 3.0}
