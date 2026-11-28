"""Weekly owner report JSON, ReportLab PDF, and optional SMTP email routes (Addendum F5)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from io import BytesIO
import os
import smtplib
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request, send_file
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from backend.auth.access import (
    error_response,
    require_restaurant_access,
    require_role,
)
from backend.ml.forecast import predict_for_restaurant
from backend.models import DailyEntry, EntryCorrection, Item, PurchaseOrder, Supplier

weekly_reports_bp = Blueprint("weekly_reports", __name__)

ACCURACY_LABEL = (
    "WAPE per item, computed by re-running the forecast for each day using only data available up to the day before"
)


def _today_in_tz(tz_name: str) -> date:
    try:
        return datetime.now(ZoneInfo(tz_name)).date()
    except Exception:
        return datetime.now(timezone.utc).date()


def _smtp_config() -> dict[str, str]:
    return {
        "host": os.getenv("SMTP_HOST", "").strip(),
        "port": os.getenv("SMTP_PORT", "587").strip(),
        "user": os.getenv("SMTP_USER", "").strip(),
        "password": os.getenv("SMTP_PASSWORD", "").strip(),
        "from_addr": os.getenv("REPORT_FROM", "").strip(),
    }


def _smtp_enabled() -> bool:
    cfg = _smtp_config()
    return bool(cfg["host"] and cfg["user"] and cfg["password"] and cfg["from_addr"])


def compute_weekly_report(db, restaurant, week_start: date) -> dict:
    rid = restaurant.id
    week_end = week_start + timedelta(days=6)
    prev_start = week_start - timedelta(days=7)
    prev_end = week_start - timedelta(days=1)
    today_tz = _today_in_tz(restaurant.timezone)

    items = db.query(Item).filter(Item.restaurant_id == rid).order_by(Item.id.asc()).all()
    active_items = [it for it in items if it.is_active]
    items_by_id = {it.id: it for it in items}

    entries = (
        db.query(DailyEntry)
        .filter(
            DailyEntry.restaurant_id == rid,
            DailyEntry.entry_date >= prev_start,
            DailyEntry.entry_date <= week_end,
        )
        .all()
    )

    cur_entries = [e for e in entries if week_start <= e.entry_date <= week_end]
    prev_entries = [e for e in entries if prev_start <= e.entry_date <= prev_end]

    cons_cur: dict[int, float] = {}
    cons_prev: dict[int, float] = {}
    waste_cur: dict[int, float] = {}
    zero_closing_days: dict[int, int] = {}
    cur_dates_by_item: dict[int, set[date]] = {}
    actual_by_item_date: dict[tuple[int, date], float] = {}

    late_approvals = 0
    for e in cur_entries:
        cons_cur[e.item_id] = cons_cur.get(e.item_id, 0.0) + float(e.consumption)
        waste_cur[e.item_id] = waste_cur.get(e.item_id, 0.0) + float(e.wasted)
        actual_by_item_date[(e.item_id, e.entry_date)] = float(e.consumption)
        cur_dates_by_item.setdefault(e.item_id, set()).add(e.entry_date)
        if float(e.closing) == 0.0:
            zero_closing_days[e.item_id] = zero_closing_days.get(e.item_id, 0) + 1
        if e.status == "submitted" and e.entry_date < (today_tz - timedelta(days=1)):
            late_approvals += 1
        elif e.status == "approved" and e.approved_at is not None:
            if e.approved_at.date() > (e.entry_date + timedelta(days=1)):
                late_approvals += 1

    for e in prev_entries:
        cons_prev[e.item_id] = cons_prev.get(e.item_id, 0.0) + float(e.consumption)

    food_cost = 0.0
    waste_cost = 0.0
    consumption_by_item: list[dict] = []
    waste_by_item: list[dict] = []
    stockout_signals: list[dict] = []

    for it in active_items:
        qty = round(cons_cur.get(it.id, 0.0), 2)
        p_qty = round(cons_prev.get(it.id, 0.0), 2)
        pct_change = round(((qty - p_qty) / p_qty) * 100, 1) if p_qty > 0 else None
        w_qty = round(waste_cur.get(it.id, 0.0), 2)
        c_unit = float(it.cost_per_unit)
        food_cost += qty * c_unit
        w_cost = round(w_qty * c_unit, 2)
        waste_cost += w_cost

        consumption_by_item.append(
            {
                "item_id": it.id,
                "item_name": it.name,
                "unit": it.unit,
                "qty": qty,
                "prev_qty": p_qty,
                "pct_change": pct_change,
            }
        )
        waste_by_item.append(
            {
                "item_id": it.id,
                "item_name": it.name,
                "unit": it.unit,
                "qty": w_qty,
                "waste_cost": w_cost,
            }
        )
        zc = zero_closing_days.get(it.id, 0)
        if it.shelf_life_days > 1 and zc > 0:
            stockout_signals.append(
                {
                    "item_id": it.id,
                    "item_name": it.name,
                    "zero_closing_days": zc,
                }
            )

    food_cost = round(food_cost, 2)
    waste_cost = round(waste_cost, 2)
    waste_pct = round((waste_cost / food_cost) * 100, 2) if food_cost > 0 else 0.0

    top_wasted_items = [
        w
        for w in sorted(waste_by_item, key=lambda x: (x["waste_cost"], x["qty"]), reverse=True)
        if w["qty"] > 0 or w["waste_cost"] > 0
    ][:3]

    # Strictly causal walk-forward accuracy per day in [week_start .. week_end]
    err_sum: dict[int, float] = {}
    act_sum: dict[int, float] = {}
    day_cnt: dict[int, int] = {}

    for day_offset in range(7):
        d = week_start + timedelta(days=day_offset)
        # Skip unnecessary predict_for_restaurant call only if there are 0 actuals on day d
        if not any(dt == d for (_, dt) in actual_by_item_date):
            continue
        preds_payload = predict_for_restaurant(db=db, restaurant=restaurant, target_date=d, persist=False)
        for p in preds_payload.get("predictions", []):
            iid = int(p["item_id"])
            pred_val = p.get("predicted_consumption")
            actual_val = actual_by_item_date.get((iid, d))
            if pred_val is None or actual_val is None:
                continue
            err_sum[iid] = err_sum.get(iid, 0.0) + abs(float(pred_val) - actual_val)
            act_sum[iid] = act_sum.get(iid, 0.0) + max(0.0, actual_val)
            day_cnt[iid] = day_cnt.get(iid, 0) + 1

    accuracy_items: list[dict] = []
    for it in active_items:
        days_n = day_cnt.get(it.id, 0)
        a_tot = act_sum.get(it.id, 0.0)
        wape = round(err_sum.get(it.id, 0.0) / a_tot, 4) if (days_n > 0 and a_tot > 0) else None
        accuracy_items.append(
            {
                "item_id": it.id,
                "item_name": it.name,
                "unit": it.unit,
                "days": days_n,
                "wape": wape,
            }
        )

    # Data discipline: missing entry days, late approvals, corrections
    missing_entry_days = 0
    for day_offset in range(7):
        d = week_start + timedelta(days=day_offset)
        if any(d not in cur_dates_by_item.get(it.id, set()) for it in active_items):
            missing_entry_days += 1

    cur_entry_ids = [e.id for e in cur_entries]
    corrections_made = (
        db.query(EntryCorrection)
        .filter(EntryCorrection.entry_id.in_(cur_entry_ids))
        .count()
        if cur_entry_ids
        else 0
    )

    # Orders sent per supplier during [week_start .. week_end]
    suppliers_by_id = {
        s.id: s.name
        for s in db.query(Supplier).filter(Supplier.restaurant_id == rid).all()
    }
    po_rows = (
        db.query(PurchaseOrder)
        .filter(
            PurchaseOrder.restaurant_id == rid,
            PurchaseOrder.for_date >= week_start,
            PurchaseOrder.for_date <= week_end,
        )
        .all()
    )
    order_counts: dict[str, int] = {}
    for po in po_rows:
        sname = suppliers_by_id.get(po.supplier_id, "No supplier set") if po.supplier_id else "No supplier set"
        order_counts[sname] = order_counts.get(sname, 0) + 1

    orders_sent = [
        {"supplier_name": name, "count": cnt}
        for name, cnt in sorted(order_counts.items())
    ]

    return {
        "restaurant_id": rid,
        "restaurant_name": restaurant.name,
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "prev_week_start": prev_start.isoformat(),
        "prev_week_end": prev_end.isoformat(),
        "summary": {
            "food_cost": food_cost,
            "waste_cost": waste_cost,
            "waste_pct_of_food_cost": waste_pct,
        },
        "consumption_by_item": consumption_by_item,
        "waste_by_item": waste_by_item,
        "top_wasted_items": top_wasted_items,
        "stockout_signals": stockout_signals,
        "forecast_accuracy": {
            "label": ACCURACY_LABEL,
            "items": accuracy_items,
        },
        "data_discipline": {
            "missing_entry_days": missing_entry_days,
            "late_approvals": late_approvals,
            "corrections_made": corrections_made,
        },
        "orders_sent": orders_sent,
        "email_enabled": _smtp_enabled(),
    }


def _pdf_table(data: list[list[str]], col_widths=None) -> Table:
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#065f46")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return tbl


def build_weekly_pdf_bytes(report: dict) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=f"Weekly Owner Report - {report['restaurant_name']}")
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph(f"SmartStock AI - Weekly Owner Report", styles["Title"]))
    story.append(
        Paragraph(
            f"{report['restaurant_name']} | Week: {report['week_start']} to {report['week_end']}",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 10))

    s = report["summary"]
    story.append(
        Paragraph(
            f"<b>Food Cost:</b> INR {s['food_cost']:,.2f} &nbsp;|&nbsp; "
            f"<b>Waste Cost:</b> INR {s['waste_cost']:,.2f} &nbsp;|&nbsp; "
            f"<b>Waste % of Food Cost:</b> {s['waste_pct_of_food_cost']}%",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 10))

    story.append(Paragraph("Consumption & Waste by Item (vs Previous Week)", styles["Heading2"]))
    waste_map = {w["item_id"]: w for w in report["waste_by_item"]}
    cons_rows = [["Item", "Qty", "Prev Week", "Change %", "Waste Qty", "Waste Cost (INR)"]]
    for c in report["consumption_by_item"]:
        w = waste_map.get(c["item_id"], {})
        chg = f"{c['pct_change']}%" if c["pct_change"] is not None else "-"
        cons_rows.append(
            [
                f"{c['item_name']} ({c['unit']})",
                str(c["qty"]),
                str(c["prev_qty"]),
                chg,
                str(w.get("qty", 0.0)),
                f"{w.get('waste_cost', 0.0):,.2f}",
            ]
        )
    story.append(_pdf_table(cons_rows))
    story.append(Spacer(1, 10))

    story.append(Paragraph("Top 3 Wasted Items", styles["Heading2"]))
    if report["top_wasted_items"]:
        top_rows = [["Item", "Waste Qty", "Waste Cost (INR)"]] + [
            [f"{w['item_name']} ({w['unit']})", str(w["qty"]), f"{w['waste_cost']:,.2f}"]
            for w in report["top_wasted_items"]
        ]
        story.append(_pdf_table(top_rows))
    else:
        story.append(Paragraph("No waste recorded this week.", styles["Normal"]))
    story.append(Spacer(1, 10))

    story.append(Paragraph("Forecast Accuracy", styles["Heading2"]))
    story.append(Paragraph(report["forecast_accuracy"]["label"], styles["Italic"]))
    story.append(Spacer(1, 4))
    acc_rows = [["Item", "Days Evaluated", "WAPE"]] + [
        [
            f"{a['item_name']} ({a['unit']})",
            str(a["days"]),
            f"{round(a['wape'] * 100, 1)}%" if a["wape"] is not None else "N/A",
        ]
        for a in report["forecast_accuracy"]["items"]
    ]
    story.append(_pdf_table(acc_rows))
    story.append(Spacer(1, 10))

    dd = report["data_discipline"]
    story.append(Paragraph("Operations, Stockouts & Data Discipline", styles["Heading2"]))
    story.append(
        Paragraph(
            f"Missing entry days: {dd['missing_entry_days']} | "
            f"Late approvals: {dd['late_approvals']} | "
            f"Corrections made: {dd['corrections_made']}",
            styles["Normal"],
        )
    )
    if report["stockout_signals"]:
        sig_txt = ", ".join(f"{x['item_name']} ({x['zero_closing_days']}d)" for x in report["stockout_signals"])
        story.append(Paragraph(f"Stockout signals (zero closing days): {sig_txt}", styles["Normal"]))
    if report["orders_sent"]:
        ord_txt = ", ".join(f"{o['supplier_name']}: {o['count']}" for o in report["orders_sent"])
        story.append(Paragraph(f"Orders sent: {ord_txt}", styles["Normal"]))

    doc.build(story)
    return buf.getvalue()


def _parse_week_start(val: str | None, tz_name: str) -> date | None:
    if not val:
        today_tz = _today_in_tz(tz_name)
        return today_tz - timedelta(days=today_tz.weekday() + 7)
    try:
        return date.fromisoformat(val.strip())
    except ValueError:
        return None


@weekly_reports_bp.get("/api/restaurants/<int:rid>/reports/weekly")
@require_role("owner")
@require_restaurant_access("rid")
def get_weekly_report(rid: int):
    week_start = _parse_week_start(request.args.get("week_start"), g.restaurant.timezone)
    if not week_start:
        return error_response("VALIDATION_ERROR", "Invalid 'week_start' (YYYY-MM-DD).", 400)

    fmt = request.args.get("format", "json").strip().lower()
    if fmt not in ("json", "pdf"):
        return error_response("VALIDATION_ERROR", "format must be 'json' or 'pdf'.", 400)

    report = compute_weekly_report(g.db, g.restaurant, week_start)
    if fmt == "pdf":
        pdf_bytes = build_weekly_pdf_bytes(report)
        return send_file(
            BytesIO(pdf_bytes),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=f"smartstock_weekly_{rid}_{week_start.isoformat()}.pdf",
        )
    return jsonify(report), 200


@weekly_reports_bp.post("/api/restaurants/<int:rid>/reports/weekly/email")
@require_role("owner")
@require_restaurant_access("rid")
def email_weekly_report(rid: int):
    if not _smtp_enabled():
        return error_response(
            "SMTP_NOT_CONFIGURED",
            "Email reporting is not configured on this server (missing SMTP_* env vars).",
            400,
        )

    data = request.get_json(silent=True) or {}
    week_start = _parse_week_start(
        request.args.get("week_start") or data.get("week_start"),
        g.restaurant.timezone,
    )
    if not week_start:
        return error_response("VALIDATION_ERROR", "Invalid 'week_start' (YYYY-MM-DD).", 400)

    report = compute_weekly_report(g.db, g.restaurant, week_start)
    pdf_bytes = build_weekly_pdf_bytes(report)
    cfg = _smtp_config()

    msg = EmailMessage()
    msg["Subject"] = f"SmartStock Weekly Report ({report['week_start']} to {report['week_end']})"
    msg["From"] = cfg["from_addr"]
    msg["To"] = g.current_user.email
    msg.set_content(
        f"Attached is your SmartStock Weekly Report for {g.restaurant.name} ({report['week_start']} to {report['week_end']})."
    )
    msg.add_attachment(
        pdf_bytes,
        maintype="application",
        subtype="pdf",
        filename=f"smartstock_weekly_{rid}_{week_start.isoformat()}.pdf",
    )

    try:
        with smtplib.SMTP(cfg["host"], int(cfg["port"]), timeout=15) as server:
            server.starttls()
            server.login(cfg["user"], cfg["password"])
            server.send_message(msg)
    except Exception as exc:
        return error_response("SMTP_ERROR", f"Failed to send email: {exc}", 502)

    return jsonify({"sent": True, "to": g.current_user.email, "week_start": week_start.isoformat()}), 200
