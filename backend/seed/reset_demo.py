"""Clean one-command reset + top-up + cache pre-warm for the demo database."""

from __future__ import annotations

from datetime import datetime, timedelta
import os
from zoneinfo import ZoneInfo

from backend.app import create_app
from backend.config import Config
from backend.db import SessionLocal, reset_postgres_sequences
from backend.models import (
    AlertDismissal,
    AuditLog,
    DailyEntry,
    Device,
    ExternalCache,
    ImportJob,
    Insight,
    Item,
    OrderSuggestion,
    Prediction,
    PurchaseOrder,
    Restaurant,
    ScaleReading,
    Supplier,
    User,
)
from backend.seed.demo import _purge_restaurant, seed_demo
from backend.seed.topup import topup_demo_entries

ALLOWED_DEMO_RESTAURANT_NAMES = {
    "Demo Non-Veg Kitchen",
    "Demo Smart Kitchen",
    "Owner B Empty Kitchen",
}


def reset_demo_db() -> dict:
    """Restore both demo kitchens cleanly up to yesterday, remove non-demo accounts/data, and pre-warm caches."""
    seed_summary = seed_demo(skip_if_exists=False)
    rid = int(seed_summary["demo_restaurant_id"])
    smart_rid = int(seed_summary.get("smart_restaurant_id") or 0)

    seed_emails = {
        Config.DEMO_OWNER_EMAIL.lower(),
        Config.DEMO_MANAGER_EMAIL.lower(),
        Config.DEMO_STAFF1_EMAIL.lower(),
        Config.DEMO_STAFF2_EMAIL.lower(),
        Config.DEMO_MANAGER2_EMAIL.lower(),
        Config.DEMO_STAFF3_EMAIL.lower(),
        "owner.b@smartstock.app",
    }

    db_clean = SessionLocal()
    try:
        extra_restaurants = db_clean.query(Restaurant).all()
        for r in extra_restaurants:
            owner_email = r.owner.email.lower() if r.owner else ""
            if owner_email not in seed_emails or r.name not in ALLOWED_DEMO_RESTAURANT_NAMES:
                _purge_restaurant(db_clean, r.id)

        non_seed_user_ids = [
            u.id for u in db_clean.query(User).all() if u.email.lower() not in seed_emails
        ]
        if non_seed_user_ids:
            db_clean.query(AuditLog).filter(AuditLog.user_id.in_(non_seed_user_ids)).delete(
                synchronize_session=False
            )
            db_clean.query(AlertDismissal).filter(AlertDismissal.user_id.in_(non_seed_user_ids)).delete(
                synchronize_session=False
            )
            db_clean.query(User).filter(User.id.in_(non_seed_user_ids)).delete(synchronize_session=False)
        db_clean.commit()
    finally:
        db_clean.close()

    topup_summary = topup_demo_entries()

    demo_rids = [r for r in (rid, smart_rid) if r]
    db = SessionLocal()
    try:
        db.query(ScaleReading).filter(ScaleReading.restaurant_id.in_(demo_rids)).delete(synchronize_session=False)
        for de in db.query(DailyEntry).filter(DailyEntry.restaurant_id.in_(demo_rids), (DailyEntry.opening_reading_id.isnot(None)) | (DailyEntry.closing_reading_id.isnot(None))).all():
            de.opening_reading_id = None
            de.closing_reading_id = None
        db.query(PurchaseOrder).filter(PurchaseOrder.restaurant_id.in_(demo_rids)).delete(synchronize_session=False)
        db.query(ImportJob).filter(ImportJob.restaurant_id.in_(demo_rids)).delete(synchronize_session=False)
        db.query(AlertDismissal).filter(AlertDismissal.restaurant_id.in_(demo_rids)).delete(synchronize_session=False)
        db.query(AuditLog).filter(AuditLog.restaurant_id.in_(demo_rids)).delete(synchronize_session=False)
        db.query(Insight).filter(Insight.restaurant_id.in_(demo_rids)).delete(synchronize_session=False)
        db.query(Prediction).filter(Prediction.restaurant_id.in_(demo_rids)).delete(synchronize_session=False)
        db.query(OrderSuggestion).filter(OrderSuggestion.restaurant_id.in_(demo_rids)).delete(synchronize_session=False)
        for dr in demo_rids:
            db.query(ExternalCache).filter(
                (ExternalCache.key.like(f"alerts:{dr}:%"))
                | (ExternalCache.key.like(f"prep:{dr}:%"))
                | (ExternalCache.key.like(f"po_idem:{dr}:%"))
            ).delete(synchronize_session=False)
        db.commit()
        reset_postgres_sequences()

        rest = db.query(Restaurant).filter(Restaurant.id == rid).first()
        today_tz = datetime.now(ZoneInfo(rest.timezone)).date()
        tomorrow_tz = today_tz + timedelta(days=1)

        pending_approvals = (
            db.query(DailyEntry)
            .filter(DailyEntry.restaurant_id == rid, DailyEntry.status == "submitted")
            .count()
        )
        smart_pending_approvals = (
            db.query(DailyEntry)
            .filter(DailyEntry.restaurant_id == smart_rid, DailyEntry.status == "submitted")
            .count()
            if smart_rid
            else 0
        )
        today_entries = (
            db.query(DailyEntry)
            .filter(DailyEntry.restaurant_id.in_(demo_rids), DailyEntry.entry_date == today_tz)
            .count()
        )
        suppliers = (
            db.query(Supplier)
            .filter(Supplier.restaurant_id == rid, Supplier.is_active.is_(True))
            .order_by(Supplier.id.asc())
            .all()
        )
        items = db.query(Item).filter(Item.restaurant_id == rid).order_by(Item.id.asc()).all()
        supplier_items = {
            s.name: [it.name for it in items if it.supplier_id == s.id]
            for s in suppliers
        }
        scale_dev = (
            db.query(Device)
            .filter(Device.restaurant_id == smart_rid, Device.device_code == "SCALE-01")
            .first()
            if smart_rid
            else None
        )
        scale_last_seen = (
            scale_dev.last_seen_at.isoformat().replace("+00:00", "Z")
            if scale_dev and scale_dev.last_seen_at
            else None
        )
        remaining_users = [
            {"id": u.id, "name": u.name, "email": u.email, "role": u.role}
            for u in db.query(User).order_by(User.id.asc()).all()
        ]
    finally:
        db.close()

    # Pre-warm: prep-plan & alerts for TODAY; predictions, orders, insights for TOMORROW (both demo kitchens)
    app = create_app({"TESTING": True})
    tc = app.test_client()
    login = tc.post(
        "/api/auth/login",
        json={"email": Config.DEMO_OWNER_EMAIL, "password": Config.DEMO_OWNER_PASSWORD},
    )
    if login.status_code != 200:
        raise RuntimeError(f"Demo owner login failed during reset: {login.get_json()}")
    hdrs = {"Authorization": f"Bearer {login.get_json()['token']}"}

    alerts_body = {"count": 0, "alerts": []}
    insights_source = "template"
    for target_rid in demo_rids:
        prep_r = tc.get(f"/api/restaurants/{target_rid}/prep-plan?date={today_tz.isoformat()}", headers=hdrs)
        alerts_r = tc.get(f"/api/restaurants/{target_rid}/alerts?date={today_tz.isoformat()}", headers=hdrs)
        preds_r = tc.get(f"/api/restaurants/{target_rid}/predictions?date={tomorrow_tz.isoformat()}", headers=hdrs)
        orders_r = tc.get(f"/api/restaurants/{target_rid}/orders?date={tomorrow_tz.isoformat()}", headers=hdrs)
        insights_r = tc.get(f"/api/restaurants/{target_rid}/insights?date={tomorrow_tz.isoformat()}", headers=hdrs)

        for label, resp in (
            ("prep-plan", prep_r),
            ("alerts", alerts_r),
            ("predictions", preds_r),
            ("orders", orders_r),
            ("insights", insights_r),
        ):
            if resp.status_code != 200:
                raise RuntimeError(f"Pre-warm failed on {label} (rid={target_rid}): {resp.status_code} {resp.get_json()}")

        if target_rid == rid:
            alerts_body = alerts_r.get_json()
            insights_source = insights_r.get_json().get("source")

    token_set = bool((os.getenv("DEMO_SCALE_TOKEN") or Config.DEMO_SCALE_TOKEN or "").strip())
    return {
        "restaurant_id": rid,
        "smart_restaurant_id": smart_rid,
        "today": today_tz.isoformat(),
        "tomorrow": tomorrow_tz.isoformat(),
        "topup_inserted": topup_summary.get("inserted", 0),
        "pending_approvals": pending_approvals,
        "smart_pending_approvals": smart_pending_approvals,
        "today_entries": today_entries,
        "suppliers": supplier_items,
        "insights_source": insights_source,
        "alerts_count": alerts_body["count"],
        "alerts": alerts_body["alerts"],
        "remaining_users": remaining_users,
        "scale_token_set": token_set,
        "scale_last_seen": scale_last_seen,
    }


if __name__ == "__main__":
    summary = reset_demo_db()
    print(f"Demo reset complete (rid={summary['restaurant_id']}, smart_rid={summary['smart_restaurant_id']}, today={summary['today']}, tomorrow={summary['tomorrow']})")
    print(f"Pending approvals: manual={summary['pending_approvals']}, sensor={summary['smart_pending_approvals']} (today entries: {summary['today_entries']})")
    print(f"DEMO_SCALE_TOKEN: {'set' if summary['scale_token_set'] else 'NOT set'} | SCALE-01 last_seen_at: {summary['scale_last_seen'] or 'never'}")
    print(f"Insights source: {summary['insights_source']}")
    print(f"Remaining users ({len(summary['remaining_users'])}):")
    for u in summary["remaining_users"]:
        print(f"  - {u['email']} ({u['role']}, id={u['id']}, name={u['name']})")
    print("Suppliers:")
    for s_name, s_items in summary["suppliers"].items():
        print(f"  - {s_name}: {', '.join(s_items)}")
    print(f"Today's alerts ({summary['alerts_count']}):")
    for al in summary["alerts"]:
        print(f"  - [{al['severity'].upper()}] [{al['type']}] {al['title']} :: {al['detail']}")
