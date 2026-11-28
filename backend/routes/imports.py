"""CSV and Excel sheet import routes (Addendum F1-A; F1-B extends for PDF/Image)."""

from __future__ import annotations

import csv
from datetime import date, datetime, timezone
import hashlib
from io import BytesIO, StringIO
import json
import re
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request, send_file
from openpyxl import Workbook, load_workbook
import pdfplumber
from PIL import Image, ImageOps
from rapidfuzz import fuzz, process

from backend.auth.access import (
    error_response,
    require_restaurant_access,
    require_role,
)
from backend.llm.gemini import extract_stock_rows_from_images
from backend.models import AuditLog, DailyEntry, ImportJob, Item
from backend.routes.alerts import invalidate_operational_caches

imports_bp = Blueprint("imports", __name__)

MAX_SHEET_BYTES = 5 * 1024 * 1024
MAX_DOC_BYTES = 10 * 1024 * 1024
MIN_IMAGE_PX = 600
FUZZY_ITEM_CUTOFF = 85.0

COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "date": ("date", "entry date", "day", "dated", "entry_date", "stock date"),
    "item": ("item", "item name", "ingredient", "product", "material", "stock item", "name"),
    "opening": ("opening", "open", "opening stock", "opening wt", "opening qty", "open stock", "start", "op stock"),
    "delivered": ("delivered", "delivery", "received", "inward", "purchase", "purchased", "added", "deliv"),
    "closing": ("closing", "close", "closing stock", "closing wt", "closing qty", "close stock", "end", "cl stock"),
    "wasted": ("wasted", "waste", "spoilage", "spoiled", "discarded", "loss", "wastage"),
    "unit": ("unit", "uom", "units"),
}


def _today_in_tz(tz_name: str) -> date:
    try:
        return datetime.now(ZoneInfo(tz_name)).date()
    except Exception:
        return datetime.now(timezone.utc).date()


def _normalize_header(raw: object) -> str:
    text = str(raw or "").strip().lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _map_columns(headers: list[object]) -> dict[str, int]:
    """Map logical field names to column indices using aliases + fuzzy header matching."""
    mapped: dict[str, int] = {}
    used_indices: set[int] = set()
    norm_headers = [_normalize_header(h) for h in headers]

    # Exact alias match first
    for idx, nh in enumerate(norm_headers):
        if not nh:
            continue
        for field, aliases in COLUMN_ALIASES.items():
            if field in mapped:
                continue
            if nh in aliases:
                mapped[field] = idx
                used_indices.add(idx)
                break

    # Token / prefix / fuzzy fallback for variants like "closing wt kg" or "opn qty"
    flat_aliases = [(field, alias) for field, aliases in COLUMN_ALIASES.items() for alias in aliases]
    for idx, nh in enumerate(norm_headers):
        if idx in used_indices or not nh:
            continue
        best_field = None
        best_score = 0.0
        for field, alias in flat_aliases:
            if field in mapped:
                continue
            if alias in nh.split():
                score = 95.0
            else:
                score = float(fuzz.WRatio(nh, alias))
            if score > best_score:
                best_score = score
                best_field = field
        if best_field and best_score >= 78.0:
            mapped[best_field] = idx
            used_indices.add(idx)

    return mapped


def _parse_date_cell(val: object) -> date | None:
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    text = str(val or "").strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        pass
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d %b %Y", "%d-%b-%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _parse_number(val: object, *, required: bool, label: str, errors: list[str]) -> float | None:
    if val is None or str(val).strip() == "":
        if required:
            errors.append(f"Missing {label} value.")
            return None
        return 0.0
    if isinstance(val, (int, float)):
        num = float(val)
    else:
        cleaned = str(val).strip().replace(",", "")
        try:
            num = float(cleaned)
        except ValueError:
            errors.append(f"Invalid number for {label}: '{val}'.")
            return None
    if num < 0:
        errors.append(f"{label.capitalize()} cannot be negative.")
    return round(num, 4)


def _yesterday_closing(db, restaurant_id: int, item_id: int, target_date: date) -> float | None:
    exact = (
        db.query(DailyEntry)
        .filter(
            DailyEntry.restaurant_id == restaurant_id,
            DailyEntry.item_id == item_id,
            DailyEntry.entry_date < target_date,
        )
        .order_by(DailyEntry.entry_date.desc())
        .first()
    )
    return float(exact.closing) if exact else None


def _match_item(raw_name: str, items: list[Item]) -> tuple[Item | None, float]:
    clean = raw_name.strip().lower()
    if not clean or not items:
        return None, 0.0
    by_lower = {it.name.strip().lower(): it for it in items}
    if clean in by_lower:
        return by_lower[clean], 100.0
    choices = {it.id: it.name.strip().lower() for it in items}
    best = process.extractOne(clean, choices, scorer=fuzz.WRatio, score_cutoff=FUZZY_ITEM_CUTOFF)
    if best is None:
        return None, 0.0
    _, score, item_id = best
    matched = next((it for it in items if it.id == item_id), None)
    return matched, round(float(score), 1)


def _extract_csv_rows(raw_bytes: bytes) -> list[list[object]]:
    text = None
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            text = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("Could not decode CSV file.")
    return [list(r) for r in csv.reader(StringIO(text))]


def _extract_xlsx_rows(raw_bytes: bytes) -> list[list[object]]:
    wb = load_workbook(BytesIO(raw_bytes), read_only=True, data_only=True)
    ws = wb.active
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    wb.close()
    return rows


def _prepare_image_bytes(raw_bytes: bytes) -> tuple[bytes, str]:
    """Validate photo type/size (>= 600px), fix EXIF rotation, return normalized bytes & mime type."""
    try:
        img = Image.open(BytesIO(raw_bytes))
        fmt = (img.format or "").upper()
        if fmt not in ("JPEG", "PNG"):
            raise ValueError("Unsupported image format. Upload JPG or PNG.")
        img = ImageOps.exif_transpose(img)
        if min(img.width, img.height) < MIN_IMAGE_PX:
            raise ValueError(f"Image must be at least {MIN_IMAGE_PX}px on both sides.")
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        out = BytesIO()
        save_fmt = "PNG" if fmt == "PNG" else "JPEG"
        img.save(out, format=save_fmt)
        mime = "image/png" if save_fmt == "PNG" else "image/jpeg"
        return out.getvalue(), mime
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Invalid image file: {exc}") from exc


def _extract_pdf_tables_or_images(raw_bytes: bytes) -> tuple[list[list[object]] | None, list[tuple[bytes, str]]]:
    """Try structured pdfplumber tables first; otherwise render PDF pages to PNG images."""
    table_rows: list[list[object]] = []
    with pdfplumber.open(BytesIO(raw_bytes)) as pdf:
        for page in pdf.pages[:5]:
            tables = page.extract_tables() or page.extract_tables(
                {"vertical_strategy": "text", "horizontal_strategy": "text"}
            )
            for tbl in tables or []:
                cleaned = [list(r) for r in tbl if r and any(c is not None and str(c).strip() != "" for c in r)]
                if len(cleaned) >= 2:
                    col_map = _map_columns(cleaned[0])
                    if "item" in col_map and "opening" in col_map and "closing" in col_map:
                        if not table_rows:
                            table_rows.extend(cleaned)
                        else:
                            table_rows.extend(cleaned[1:])
        if table_rows:
            return table_rows, []

        rendered_images: list[tuple[bytes, str]] = []
        for page in pdf.pages[:5]:
            pil_img = page.to_image(resolution=150).original
            if pil_img.mode != "RGB":
                pil_img = pil_img.convert("RGB")
            buf = BytesIO()
            pil_img.save(buf, format="PNG")
            rendered_images.append((buf.getvalue(), "image/png"))
        return None, rendered_images


def _build_preview_rows(
    raw_rows: list[list[object]],
    col_map: dict[str, int],
    *,
    db,
    rid: int,
    user,
    today_tz: date,
    items: list[Item],
    ai_extracted: bool = False,
) -> list[dict]:
    preview: list[dict] = []

    def cell(row: list[object], field: str) -> object:
        idx = col_map.get(field)
        if idx is None or idx >= len(row):
            return None
        return row[idx]

    for raw_idx, row in enumerate(raw_rows):
        if all(c is None or str(c).strip() == "" for c in row):
            continue

        row_errors: list[str] = []
        row_warnings: list[str] = []

        parsed_date = _parse_date_cell(cell(row, "date"))
        if parsed_date is None:
            row_errors.append("Invalid or missing date.")

        raw_item = str(cell(row, "item") or "").strip()
        matched_item, match_score = _match_item(raw_item, items)
        if not raw_item:
            row_errors.append("Missing item name.")
        elif matched_item is None:
            row_errors.append(f"Unknown item '{raw_item}'. Select a matching item.")

        opening = _parse_number(cell(row, "opening"), required=True, label="opening", errors=row_errors)
        delivered = _parse_number(cell(row, "delivered"), required=False, label="delivered", errors=row_errors)
        closing = _parse_number(cell(row, "closing"), required=True, label="closing", errors=row_errors)
        wasted = _parse_number(cell(row, "wasted"), required=False, label="wasted", errors=row_errors)

        consumption: float | None = None
        if opening is not None and delivered is not None and closing is not None and wasted is not None:
            consumption = round(opening + delivered - closing - wasted, 4)
            if consumption < 0:
                row_errors.append(f"Negative consumption ({consumption}).")

        if parsed_date is not None:
            if user.role == "staff" and parsed_date != today_tz:
                row_errors.append("Staff can only enter stock for today.")

            if matched_item is not None:
                existing = (
                    db.query(DailyEntry)
                    .filter(
                        DailyEntry.restaurant_id == rid,
                        DailyEntry.item_id == matched_item.id,
                        DailyEntry.entry_date == parsed_date,
                    )
                    .first()
                )
                if existing:
                    if existing.status == "approved":
                        row_errors.append(
                            f"Entry for {matched_item.name} on {parsed_date.isoformat()} is already approved."
                        )
                    elif user.role == "staff" and existing.entered_by != user.id:
                        row_errors.append("Staff cannot overwrite another user's submitted entry.")
                    else:
                        row_warnings.append("Will overwrite existing submitted entry.")

                if opening is not None:
                    y_close = _yesterday_closing(db, rid, matched_item.id, parsed_date)
                    if y_close is not None and y_close > 0 and abs(opening - y_close) / y_close > 0.05:
                        row_warnings.append(
                            f"Opening ({opening}) differs from yesterday's closing ({y_close}) by more than 5%."
                        )

        preview.append(
            {
                "row_index": len(preview),
                "date": parsed_date.isoformat() if parsed_date else str(cell(row, "date") or "").strip(),
                "raw_item": raw_item,
                "item_id": matched_item.id if matched_item else None,
                "matched_item_name": matched_item.name if matched_item else None,
                "match_score": match_score,
                "unit": matched_item.unit if matched_item else str(cell(row, "unit") or "").strip() or None,
                "opening": opening,
                "delivered": delivered if delivered is not None else 0.0,
                "closing": closing,
                "wasted": wasted if wasted is not None else 0.0,
                "consumption": consumption,
                "ai_extracted": ai_extracted,
                "errors": row_errors,
                "warnings": row_warnings,
            }
        )

    return preview


def _serialize_import(imp: ImportJob, rows: list[dict], items: list[Item] | None = None) -> dict:
    with_errors = sum(1 for r in rows if r.get("errors"))
    payload = {
        "id": imp.id,
        "restaurant_id": imp.restaurant_id,
        "filename": imp.filename,
        "file_type": imp.file_type,
        "status": imp.status,
        "created_at": imp.created_at.isoformat().replace("+00:00", "Z") if imp.created_at else None,
        "rows": rows,
        "summary": {
            "total": len(rows),
            "valid": len(rows) - with_errors,
            "with_errors": with_errors,
        },
    }
    if items is not None:
        payload["items"] = [{"id": it.id, "name": it.name, "unit": it.unit} for it in items]
    return payload


@imports_bp.get("/api/restaurants/<int:rid>/imports/template")
@require_role("owner", "manager", "staff")
@require_restaurant_access("rid")
def download_import_template(rid: int):
    today_tz = _today_in_tz(g.restaurant.timezone).isoformat()
    items = (
        g.db.query(Item)
        .filter(Item.restaurant_id == rid, Item.is_active.is_(True))
        .order_by(Item.id.asc())
        .all()
    )

    wb = Workbook()
    ws = wb.active
    ws.title = "Daily Stock"
    ws.append(["date", "item", "unit", "opening", "delivered", "closing", "wasted"])
    for it in items:
        ws.append([today_tz, it.name, it.unit, 0, 0, 0, 0])

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=f"smartstock_template_rid_{rid}.xlsx",
    )


@imports_bp.post("/api/restaurants/<int:rid>/imports")
@require_role("owner", "manager", "staff")
@require_restaurant_access("rid")
def upload_import_preview(rid: int):
    uploaded = request.files.get("file")
    if not uploaded or not uploaded.filename:
        return error_response("VALIDATION_ERROR", "Multipart 'file' field is required.", 400)

    filename = uploaded.filename.strip()
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in {"csv", "xlsx", "pdf", "jpg", "jpeg", "png"}:
        return error_response(
            "UNSUPPORTED_FILE",
            "Only .csv, .xlsx, .pdf, .jpg, .jpeg, and .png files are supported.",
            400,
        )

    is_sheet = ext in {"csv", "xlsx"}
    max_bytes = MAX_SHEET_BYTES if is_sheet else MAX_DOC_BYTES
    file_type = ext if ext in {"csv", "xlsx", "pdf"} else "image"

    raw_bytes = uploaded.read()
    if not raw_bytes:
        return error_response("VALIDATION_ERROR", "Uploaded file is empty.", 400)
    if len(raw_bytes) > max_bytes:
        limit_mb = 5 if is_sheet else 10
        return error_response("FILE_TOO_LARGE", f"Files of this type must be {limit_mb} MB or smaller.", 400)

    file_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    duplicate = (
        g.db.query(ImportJob)
        .filter(ImportJob.restaurant_id == rid, ImportJob.file_sha256 == file_sha256)
        .first()
    )
    if duplicate:
        return error_response(
            "DUPLICATE_IMPORT",
            "This file was already uploaded for this restaurant.",
            409,
            {"existing_import_id": duplicate.id},
        )

    items = (
        g.db.query(Item)
        .filter(Item.restaurant_id == rid, Item.is_active.is_(True))
        .order_by(Item.id.asc())
        .all()
    )
    today_tz = _today_in_tz(g.restaurant.timezone)

    ai_extracted = False
    if is_sheet:
        try:
            table_rows = _extract_csv_rows(raw_bytes) if ext == "csv" else _extract_xlsx_rows(raw_bytes)
        except Exception as exc:
            return error_response("PARSE_ERROR", f"Could not parse {ext.upper()} file: {exc}", 400)

        non_empty = [r for r in table_rows if any(c is not None and str(c).strip() != "" for c in r)]
        if len(non_empty) < 2:
            return error_response("VALIDATION_ERROR", "Spreadsheet must contain a header row and at least one data row.", 400)

        col_map = _map_columns(non_empty[0])
        if "item" not in col_map or "opening" not in col_map or "closing" not in col_map:
            return error_response(
                "VALIDATION_ERROR",
                "Could not detect required columns (item, opening, closing).",
                400,
                {"detected_columns": col_map},
            )
        data_rows = non_empty[1:]
    else:
        doc_images: list[tuple[bytes, str]] = []
        structured_rows: list[list[object]] | None = None
        if ext == "pdf":
            try:
                structured_rows, doc_images = _extract_pdf_tables_or_images(raw_bytes)
            except Exception as exc:
                return error_response("PARSE_ERROR", f"Could not read PDF file: {exc}", 400)
        else:
            try:
                doc_images = [_prepare_image_bytes(raw_bytes)]
            except ValueError as exc:
                return error_response("VALIDATION_ERROR", str(exc), 400)

        if structured_rows is not None:
            col_map = _map_columns(structured_rows[0])
            data_rows = structured_rows[1:]
        else:
            ai_rows = extract_stock_rows_from_images(
                doc_images,
                item_names=[it.name for it in items],
                default_date=today_tz.isoformat(),
            )
            if not ai_rows:
                failed_imp = ImportJob(
                    restaurant_id=rid,
                    uploaded_by=g.current_user.id,
                    filename=filename[:255],
                    file_sha256=file_sha256,
                    file_type=file_type,
                    status="failed",
                    rows_json="[]",
                )
                g.db.add(failed_imp)
                g.db.commit()
                return error_response(
                    "UNREADABLE_DOCUMENT",
                    "Could not read this document, please enter manually",
                    422,
                    {"import_id": failed_imp.id},
                )
            col_map = {"date": 0, "item": 1, "opening": 2, "delivered": 3, "closing": 4, "wasted": 5}
            data_rows = [
                [r["date"], r["item"], r["opening"], r["delivered"], r["closing"], r["wasted"]]
                for r in ai_rows
            ]
            ai_extracted = True

    preview_rows = _build_preview_rows(
        data_rows,
        col_map,
        db=g.db,
        rid=rid,
        user=g.current_user,
        today_tz=today_tz,
        items=items,
        ai_extracted=ai_extracted,
    )

    imp = ImportJob(
        restaurant_id=rid,
        uploaded_by=g.current_user.id,
        filename=filename[:255],
        file_sha256=file_sha256,
        file_type=file_type,
        status="preview",
        rows_json=json.dumps(preview_rows),
    )
    g.db.add(imp)
    g.db.commit()
    g.db.refresh(imp)

    item_options = [{"id": it.id, "name": it.name, "unit": it.unit} for it in items]
    return (
        jsonify(
            {
                "import": _serialize_import(imp, preview_rows, items=items),
                "items": item_options,
            }
        ),
        201,
    )


@imports_bp.post("/api/restaurants/<int:rid>/imports/<int:import_id>/commit")
@require_role("owner", "manager", "staff")
@require_restaurant_access("rid")
def commit_import(rid: int, import_id: int):
    imp = (
        g.db.query(ImportJob)
        .filter(ImportJob.id == import_id, ImportJob.restaurant_id == rid)
        .first()
    )
    if not imp:
        return error_response("NOT_FOUND", "Import batch not found.", 404)

    data = request.get_json(silent=True) or {}
    rows = data.get("rows")
    if rows is None:
        rows = json.loads(imp.rows_json or "[]")
    if not isinstance(rows, list):
        return error_response("VALIDATION_ERROR", "'rows' must be a list.", 400)

    items_by_id = {
        it.id: it for it in g.db.query(Item).filter(Item.restaurant_id == rid).all()
    }
    today_tz = _today_in_tz(g.restaurant.timezone)
    user = g.current_user

    saved_count = 0
    skipped: list[dict] = []
    warnings: list[dict] = []
    batch_entries: dict[tuple[int, date], DailyEntry] = {}

    for idx, row in enumerate(rows):
        row_index = row.get("row_index", idx) if isinstance(row, dict) else idx
        if not isinstance(row, dict):
            skipped.append({"row_index": row_index, "error": "Invalid row payload."})
            continue

        entry_date = _parse_date_cell(row.get("date"))
        if not entry_date:
            skipped.append({"row_index": row_index, "error": "Valid 'date' (YYYY-MM-DD) is required."})
            continue

        if user.role == "staff" and entry_date != today_tz:
            skipped.append({"row_index": row_index, "error": "Staff can only enter or overwrite stock for today."})
            continue

        try:
            item_id = int(row.get("item_id"))
        except (TypeError, ValueError):
            skipped.append({"row_index": row_index, "error": "No valid item selected."})
            continue

        item = items_by_id.get(item_id)
        if not item:
            skipped.append({"row_index": row_index, "error": f"Item {item_id} not found in this restaurant."})
            continue

        try:
            opening = float(row["opening"])
            delivered = float(row.get("delivered", 0.0) or 0.0)
            closing = float(row["closing"])
            wasted = float(row.get("wasted", 0.0) or 0.0)
        except (KeyError, TypeError, ValueError):
            skipped.append({"row_index": row_index, "error": "Opening, delivered, closing, and wasted must be numeric."})
            continue

        if opening < 0 or delivered < 0 or closing < 0 or wasted < 0:
            skipped.append({"row_index": row_index, "error": "Quantities cannot be negative."})
            continue

        consumption = round(opening + delivered - closing - wasted, 4)
        if consumption < 0:
            skipped.append(
                {
                    "row_index": row_index,
                    "error": f"Computed consumption ({consumption}) is negative for {item.name}.",
                }
            )
            continue

        existing = batch_entries.get((item_id, entry_date)) or (
            g.db.query(DailyEntry)
            .filter(
                DailyEntry.restaurant_id == rid,
                DailyEntry.item_id == item_id,
                DailyEntry.entry_date == entry_date,
            )
            .first()
        )
        if existing:
            if existing.status == "approved":
                skipped.append(
                    {
                        "row_index": row_index,
                        "error": f"Entry for {item.name} on {entry_date.isoformat()} is already approved.",
                    }
                )
                continue
            if user.role == "staff" and existing.entered_by != user.id:
                skipped.append(
                    {
                        "row_index": row_index,
                        "error": "Staff can only overwrite their own submitted entry for today.",
                    }
                )
                continue
            existing.opening = opening
            existing.delivered = delivered
            existing.closing = closing
            existing.wasted = wasted
            existing.consumption = consumption
            existing.updated_at = datetime.now(timezone.utc)
            batch_entries[(item_id, entry_date)] = existing
        else:
            entry = DailyEntry(
                restaurant_id=rid,
                item_id=item_id,
                entry_date=entry_date,
                opening=opening,
                delivered=delivered,
                closing=closing,
                wasted=wasted,
                consumption=consumption,
                status="submitted",
                entered_by=user.id,
                entered_by_role=user.role,
            )
            g.db.add(entry)
            batch_entries[(item_id, entry_date)] = entry

        y_close = _yesterday_closing(g.db, rid, item_id, entry_date)
        if y_close is not None and y_close > 0 and abs(opening - y_close) / y_close > 0.05:
            warnings.append(
                {
                    "row_index": row_index,
                    "item_id": item_id,
                    "code": "OPENING_MISMATCH",
                    "message": f"Opening ({opening}) differs from yesterday's closing ({y_close}) by more than 5%.",
                }
            )
        saved_count += 1

    imp.status = "committed"
    imp.committed_at = datetime.now(timezone.utc)
    imp.rows_json = json.dumps(rows)
    g.db.add(
        AuditLog(
            restaurant_id=rid,
            user_id=user.id,
            action="import",
            entity="imports",
            entity_id=imp.id,
            detail_json=json.dumps(
                {
                    "filename": imp.filename,
                    "file_type": imp.file_type,
                    "saved_count": saved_count,
                    "skipped_count": len(skipped),
                }
            ),
            at=datetime.now(timezone.utc),
        )
    )
    invalidate_operational_caches(g.db, rid)
    g.db.commit()

    return (
        jsonify(
            {
                "import_id": imp.id,
                "status": imp.status,
                "saved_count": saved_count,
                "skipped_count": len(skipped),
                "skipped": skipped,
                "warnings": warnings,
            }
        ),
        200,
    )
