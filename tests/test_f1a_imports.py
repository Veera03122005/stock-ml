"""Offline tests for Addendum F1-A: CSV and XLSX sheet imports."""

from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from zoneinfo import ZoneInfo

from openpyxl import Workbook, load_workbook

from backend.db import SessionLocal
from backend.models import AuditLog, DailyEntry
from tests.conftest import auth_header


def _today_ist() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def test_template_download_and_xlsx_happy_path(client, world):
    headers = auth_header(world["tokens"]["mgr1"])
    rid = world["restaurants"]["r1"]

    tmpl = client.get(f"/api/restaurants/{rid}/imports/template", headers=headers)
    assert tmpl.status_code == 200
    assert "spreadsheetml.sheet" in tmpl.content_type

    wb = load_workbook(BytesIO(tmpl.data), data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    assert rows[0][:2] == ("date", "item")
    assert any("Chicken" in str(r[1]) for r in rows[1:])

    # Upload flexible XLSX with misspellings & flexible column headers
    up_wb = Workbook()
    up_ws = up_wb.active
    up_ws.append(["Day", "Ingredient", "Open", "Inward", "Closing Wt", "Spoilage"])
    today_s = _today_ist().isoformat()
    up_ws.append([today_s, "chiken", 4.0, 20.0, 3.0, 1.0])
    buf = BytesIO()
    up_wb.save(buf)
    buf.seek(0)

    up_resp = client.post(
        f"/api/restaurants/{rid}/imports",
        headers=headers,
        data={"file": (buf, "sheet.xlsx")},
        content_type="multipart/form-data",
    )
    assert up_resp.status_code == 201, up_resp.get_json()
    imp = up_resp.get_json()["import"]
    assert imp["file_type"] == "xlsx"
    assert len(imp["rows"]) == 1
    row = imp["rows"][0]
    assert row["matched_item_name"] == "Chicken"
    assert row["match_score"] >= 85.0
    assert row["consumption"] == 20.0
    assert row["errors"] == []

    # Commit saves as submitted (not approved) and logs audit_log action='import'
    commit_resp = client.post(
        f"/api/restaurants/{rid}/imports/{imp['id']}/commit",
        headers=headers,
        json={"rows": imp["rows"]},
    )
    assert commit_resp.status_code == 200, commit_resp.get_json()
    cdata = commit_resp.get_json()
    assert cdata["saved_count"] == 1
    assert cdata["skipped_count"] == 0

    db = SessionLocal()
    try:
        saved = (
            db.query(DailyEntry)
            .filter(
                DailyEntry.restaurant_id == rid,
                DailyEntry.item_id == row["item_id"],
                DailyEntry.entry_date == _today_ist(),
            )
            .first()
        )
        assert saved is not None
        assert saved.status == "submitted"
        assert saved.consumption == 20.0
        audit = (
            db.query(AuditLog)
            .filter(AuditLog.restaurant_id == rid, AuditLog.action == "import")
            .first()
        )
        assert audit is not None
    finally:
        db.close()


def test_csv_unknown_item_and_duplicate_409(client, world):
    headers = auth_header(world["tokens"]["owner_a"])
    rid = world["restaurants"]["r1"]
    today_s = _today_ist().isoformat()
    csv_bytes = (
        "Date,Item,Opening Stock,Delivered,Closing Stock,Wasted\n"
        f"{today_s},chiken,5,10,3,1\n"
        f"{today_s},unicorn_truffle,2,0,1,0\n"
    ).encode("utf-8")

    r1 = client.post(
        f"/api/restaurants/{rid}/imports",
        headers=headers,
        data={"file": (BytesIO(csv_bytes), "daily.csv")},
        content_type="multipart/form-data",
    )
    assert r1.status_code == 201, r1.get_json()
    rows = r1.get_json()["import"]["rows"]
    assert len(rows) == 2
    assert rows[0]["matched_item_name"] == "Chicken"
    assert rows[1]["item_id"] is None
    assert any("Unknown item" in e for e in rows[1]["errors"])

    # Duplicate SHA256 for same restaurant returns 409
    dup = client.post(
        f"/api/restaurants/{rid}/imports",
        headers=headers,
        data={"file": (BytesIO(csv_bytes), "daily_copy.csv")},
        content_type="multipart/form-data",
    )
    assert dup.status_code == 409


def test_staff_past_date_flagged_and_not_saved_on_commit(client, world):
    headers = auth_header(world["tokens"]["staff1"])
    rid = world["restaurants"]["r1"]
    rice_id = world["items"]["r1_rice"]
    past_day = (_today_ist() - timedelta(days=25)).isoformat()
    csv_bytes = (
        "date,item,opening,delivered,closing,wasted\n"
        f"{past_day},Rice,5,10,2,1\n"
    ).encode("utf-8")

    prev = client.post(
        f"/api/restaurants/{rid}/imports",
        headers=headers,
        data={"file": (BytesIO(csv_bytes), "past.csv")},
        content_type="multipart/form-data",
    )
    assert prev.status_code == 201
    prev_body = prev.get_json()
    assert len(prev_body["items"]) >= 1
    assert "cost_per_unit" not in str(prev_body["items"])
    imp = prev_body["import"]
    assert len(imp["items"]) == len(prev_body["items"])
    assert any("today" in e.lower() for e in imp["rows"][0]["errors"])

    commit = client.post(
        f"/api/restaurants/{rid}/imports/{imp['id']}/commit",
        headers=headers,
        json={"rows": imp["rows"]},
    )
    assert commit.status_code == 200
    cdata = commit.get_json()
    assert cdata["saved_count"] == 0
    assert cdata["skipped_count"] == 1

    db = SessionLocal()
    try:
        past_entry = (
            db.query(DailyEntry)
            .filter(
                DailyEntry.restaurant_id == rid,
                DailyEntry.item_id == rice_id,
                DailyEntry.entry_date == date.fromisoformat(past_day),
            )
            .first()
        )
        assert past_entry is None
    finally:
        db.close()


def test_cross_restaurant_import_forbidden_and_approved_protected(client, world):
    manager_headers = auth_header(world["tokens"]["mgr1"])
    r2_id = world["restaurants"]["r2"]
    today_s = _today_ist().isoformat()
    csv_bytes = (
        "date,item,opening,delivered,closing,wasted\n"
        f"{today_s},Chicken,4,10,2,0\n"
    ).encode("utf-8")

    resp = client.post(
        f"/api/restaurants/{r2_id}/imports",
        headers=manager_headers,
        data={"file": (BytesIO(csv_bytes), "r2.csv")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 403

    # Verify already-approved row in r1 cannot be overwritten via import
    r1_id = world["restaurants"]["r1"]
    chicken_id = world["items"]["r1_chicken"]
    db = SessionLocal()
    try:
        existing = (
            db.query(DailyEntry)
            .filter(
                DailyEntry.restaurant_id == r1_id,
                DailyEntry.item_id == chicken_id,
                DailyEntry.entry_date == _today_ist(),
            )
            .first()
        )
        if existing:
            existing.status = "approved"
            existing.approved_at = datetime.now(timezone.utc)
        else:
            db.add(
                DailyEntry(
                    restaurant_id=r1_id,
                    item_id=chicken_id,
                    entry_date=_today_ist(),
                    opening=4.0,
                    delivered=10.0,
                    closing=2.0,
                    wasted=0.0,
                    consumption=12.0,
                    status="approved",
                    entered_by=1,
                    entered_by_role="owner",
                    approved_by=1,
                    approved_at=datetime.now(timezone.utc),
                )
            )
        db.commit()
    finally:
        db.close()

    prev = client.post(
        f"/api/restaurants/{r1_id}/imports",
        headers=manager_headers,
        data={"file": (BytesIO(csv_bytes), "approved_block.csv")},
        content_type="multipart/form-data",
    )
    assert prev.status_code == 201
    imp = prev.get_json()["import"]
    assert any("approved" in e.lower() for e in imp["rows"][0]["errors"])

    comm = client.post(
        f"/api/restaurants/{r1_id}/imports/{imp['id']}/commit",
        headers=manager_headers,
        json={"rows": imp["rows"]},
    )
    assert comm.status_code == 200
    assert comm.get_json()["saved_count"] == 0
    assert comm.get_json()["skipped_count"] == 1


def test_staff_import_preview_includes_items_without_costs_and_allows_reassignment(client, world):
    staff_headers = auth_header(world["tokens"]["staff1"])
    r1_id = world["restaurants"]["r1"]
    chicken_id = world["items"]["r1_chicken"]
    today_s = _today_ist().isoformat()

    csv_bytes = (
        "date,item,opening,delivered,closing,wasted\n"
        f"{today_s},unknown_poultry,5,15,2,1\n"
    ).encode("utf-8")

    prev = client.post(
        f"/api/restaurants/{r1_id}/imports",
        headers=staff_headers,
        data={"file": (BytesIO(csv_bytes), "staff_upload.csv")},
        content_type="multipart/form-data",
    )
    assert prev.status_code == 201, prev.get_json()
    body = prev.get_json()
    assert "items" in body
    assert len(body["items"]) >= 2
    for it in body["items"]:
        assert {"id", "name", "unit"} <= set(it.keys())
        assert "cost_per_unit" not in it

    # Staff reassigns the unmatched row using the item id returned in preview
    rows = body["import"]["rows"]
    rows[0]["item_id"] = chicken_id
    comm = client.post(
        f"/api/restaurants/{r1_id}/imports/{body['import']['id']}/commit",
        headers=staff_headers,
        json={"rows": rows},
    )
    assert comm.status_code == 200
    assert comm.get_json()["saved_count"] == 1
