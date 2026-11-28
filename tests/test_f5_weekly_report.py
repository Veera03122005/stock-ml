"""Offline tests for Addendum F5: Weekly owner report JSON, causality, and PDF."""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from backend.db import SessionLocal
from backend.models import DailyEntry, EntryCorrection, PurchaseOrder
from tests.conftest import auth_header


def _today_ist() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def test_weekly_report_numbers_rbac_causality_and_pdf(client, world):
    rid = world["restaurants"]["r1"]
    chicken_id = world["items"]["r1_chicken"]
    rice_id = world["items"]["r1_rice"]
    owner_h = auth_header(world["tokens"]["owner_a"])
    manager_h = auth_header(world["tokens"]["mgr1"])
    staff_h = auth_header(world["tokens"]["staff1"])

    assert client.get(f"/api/restaurants/{rid}/reports/weekly", headers=manager_h).status_code == 403
    assert client.get(f"/api/restaurants/{rid}/reports/weekly", headers=staff_h).status_code == 403

    # Build a deterministic 21-day history ending yesterday:
    # days -21..-15: prior week (or prior baseline), days -14..-8: prev week, days -7..-1: target week
    today = _today_ist()
    week_start = today - timedelta(days=7)
    history_start = today - timedelta(days=25)

    db = SessionLocal()
    try:
        db.query(DailyEntry).filter(DailyEntry.restaurant_id == rid).delete()
        db.commit()

        for d_off in range(25, 0, -1):
            d = today - timedelta(days=d_off)
            is_target_week = week_start <= d <= (week_start + timedelta(days=6))
            cons = 20.0 if is_target_week else 10.0
            waste = 2.0 if is_target_week else 1.0
            closing = 0.0 if (is_target_week and d == week_start + timedelta(days=1)) else 5.0
            for item_id in (chicken_id, rice_id):
                e = DailyEntry(
                    restaurant_id=rid,
                    item_id=item_id,
                    entry_date=d,
                    opening=10.0,
                    delivered=30.0,
                    closing=closing,
                    wasted=waste,
                    consumption=cons,
                    status="approved",
                    entered_by=world["users"]["staff1"],
                    entered_by_role="staff",
                    approved_by=world["users"]["mgr1"],
                    approved_at=datetime.combine(d, datetime.min.time(), tzinfo=timezone.utc),
                )
                db.add(e)
        db.flush()

        one_entry = (
            db.query(DailyEntry)
            .filter(DailyEntry.restaurant_id == rid, DailyEntry.item_id == chicken_id, DailyEntry.entry_date == week_start)
            .first()
        )
        db.add(
            EntryCorrection(
                entry_id=one_entry.id,
                field="wasted",
                old_value=1.0,
                new_value=2.0,
                reason="Scale fix",
                corrected_by=world["users"]["mgr1"],
                corrected_at=datetime.now(timezone.utc),
            )
        )
        db.add(
            PurchaseOrder(
                restaurant_id=rid,
                supplier_id=None,
                for_date=week_start + timedelta(days=2),
                lines_json="[]",
                channel="copy",
                sent_by=world["users"]["mgr1"],
                sent_at=datetime.now(timezone.utc),
            )
        )
        db.commit()
    finally:
        db.close()

    resp = client.get(
        f"/api/restaurants/{rid}/reports/weekly?week_start={week_start.isoformat()}",
        headers=owner_h,
    )
    assert resp.status_code == 200, resp.get_json()
    body = resp.get_json()

    assert body["forecast_accuracy"]["label"] == (
        "WAPE per item, computed by re-running the forecast for each day using only data available up to the day before"
    )
    ch_cons = next(c for c in body["consumption_by_item"] if c["item_id"] == chicken_id)
    assert ch_cons["qty"] == 140.0       # 7 * 20
    assert ch_cons["prev_qty"] == 70.0   # 7 * 10
    assert ch_cons["pct_change"] == 100.0
    assert body["data_discipline"]["corrections_made"] == 1
    assert body["data_discipline"]["missing_entry_days"] == 0
    # Perishables (shelf_life_days <= 1, like Chicken) excluded from zero_closing_days
    assert not any(s["item_id"] == chicken_id for s in body["stockout_signals"])
    assert any(s["item_id"] == rice_id and s["zero_closing_days"] == 1 for s in body["stockout_signals"])
    assert body["orders_sent"][0]["count"] == 1

    baseline_acc = body["forecast_accuracy"]["items"]

    # Corrupt FUTURE rows (target week end & tomorrow) — walk-forward forecast WAPE checks strictly earlier days
    # Wait: if we add future rows AFTER week_end, forecast accuracy for week_start..week_end MUST be identical!
    db = SessionLocal()
    try:
        for future_off in (0, 1):
            fd = today + timedelta(days=future_off)
            for item_id in (chicken_id, rice_id):
                db.add(
                    DailyEntry(
                        restaurant_id=rid,
                        item_id=item_id,
                        entry_date=fd,
                        opening=0.0,
                        delivered=9999.0,
                        closing=0.0,
                        wasted=0.0,
                        consumption=9999.0,
                        status="approved",
                        entered_by=world["users"]["owner_a"],
                        entered_by_role="owner",
                        approved_by=world["users"]["owner_a"],
                        approved_at=datetime.now(timezone.utc),
                    )
                )
        db.commit()
    finally:
        db.close()

    resp_after = client.get(
        f"/api/restaurants/{rid}/reports/weekly?week_start={week_start.isoformat()}",
        headers=owner_h,
    )
    assert resp_after.status_code == 200
    assert resp_after.get_json()["forecast_accuracy"]["items"] == baseline_acc

    # Verify PDF download returns non-empty valid PDF header
    pdf_resp = client.get(
        f"/api/restaurants/{rid}/reports/weekly?week_start={week_start.isoformat()}&format=pdf",
        headers=owner_h,
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.content_type == "application/pdf"
    assert pdf_resp.data.startswith(b"%PDF")
    assert len(pdf_resp.data) > 500
