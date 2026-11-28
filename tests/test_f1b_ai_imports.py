"""Offline tests for Addendum F1-B: Photo and PDF imports via mocked Gemini."""

from datetime import datetime
from io import BytesIO
import json
from zoneinfo import ZoneInfo

from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle

from backend.db import SessionLocal
from backend.llm import gemini as gemini_mod
from backend.models import ImportJob
from tests.conftest import auth_header


def _today_ist() -> str:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()


def _make_png_bytes(width: int = 800, height: int = 800) -> bytes:
    img = Image.new("RGB", (width, height), color=(240, 240, 240))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_image_import_valid_gemini_and_no_cost_sent(client, world, monkeypatch):
    rid = world["restaurants"]["r1"]
    headers = auth_header(world["tokens"]["mgr1"])
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key")

    captured_prompts: list[str] = []

    def _fake_vision(prompt, image_bytes, mime_type, model_name, api_key):
        captured_prompts.append(prompt)
        return json.dumps(
            {
                "rows": [
                    {
                        "date": _today_ist(),
                        "item": "Chicken",
                        "opening": 5,
                        "delivered": 20,
                        "closing": 3,
                        "wasted": 1,
                    }
                ]
            }
        )

    monkeypatch.setattr(gemini_mod, "_call_gemini_vision", _fake_vision)

    img_bytes = _make_png_bytes(800, 700)
    resp = client.post(
        f"/api/restaurants/{rid}/imports",
        headers=headers,
        data={"file": (BytesIO(img_bytes), "ledger.png")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201, resp.get_json()
    imp = resp.get_json()["import"]
    assert imp["file_type"] == "image"
    assert imp["status"] == "preview"
    assert len(imp["rows"]) == 1
    row = imp["rows"][0]
    assert row["ai_extracted"] is True
    assert row["matched_item_name"] == "Chicken"
    assert row["consumption"] == 21.0

    # Ensure zero cost terms or rupee values were sent to Gemini
    assert captured_prompts
    for p in captured_prompts:
        assert "cost_per_unit" not in p
        assert "₹" not in p

    # Small image (< 600px) rejected
    small_resp = client.post(
        f"/api/restaurants/{rid}/imports",
        headers=headers,
        data={"file": (BytesIO(_make_png_bytes(300, 300)), "tiny.png")},
        content_type="multipart/form-data",
    )
    assert small_resp.status_code == 400


def test_image_import_retries_once_on_invalid_reply(client, world, monkeypatch):
    rid = world["restaurants"]["r1"]
    headers = auth_header(world["tokens"]["owner_a"])
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key")

    calls = {"n": 0}

    def _flaky_vision(prompt, image_bytes, mime_type, model_name, api_key):
        calls["n"] += 1
        if calls["n"] == 1:
            return "not valid json at all!"
        return json.dumps(
            {
                "rows": [
                    {
                        "date": _today_ist(),
                        "item": "Rice",
                        "opening": 10,
                        "delivered": 5,
                        "closing": 8,
                        "wasted": 0,
                    }
                ]
            }
        )

    monkeypatch.setattr(gemini_mod, "_call_gemini_vision", _flaky_vision)

    resp = client.post(
        f"/api/restaurants/{rid}/imports",
        headers=headers,
        data={"file": (BytesIO(_make_png_bytes(700, 700)), "retry.png")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201, resp.get_json()
    assert calls["n"] == 2
    assert resp.get_json()["import"]["rows"][0]["ai_extracted"] is True


def test_image_import_total_failure_records_failed_and_returns_422(client, world, monkeypatch):
    rid = world["restaurants"]["r1"]
    headers = auth_header(world["tokens"]["owner_a"])
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key")

    calls = {"n": 0}

    def _always_bad(prompt, image_bytes, mime_type, model_name, api_key):
        calls["n"] += 1
        return "{broken"

    monkeypatch.setattr(gemini_mod, "_call_gemini_vision", _always_bad)

    resp = client.post(
        f"/api/restaurants/{rid}/imports",
        headers=headers,
        data={"file": (BytesIO(_make_png_bytes(650, 650)), "bad.png")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 422
    assert calls["n"] == 2
    assert "Could not read this document, please enter manually" in resp.get_json()["error"]["message"]

    db = SessionLocal()
    try:
        failed_job = db.query(ImportJob).filter(ImportJob.restaurant_id == rid, ImportJob.status == "failed").first()
        assert failed_job is not None
    finally:
        db.close()


def test_pdf_table_extraction_with_pdfplumber(client, world):
    rid = world["restaurants"]["r1"]
    headers = auth_header(world["tokens"]["owner_a"])
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter)
    tbl = Table(
        [
            ["date", "item", "opening", "delivered", "closing", "wasted"],
            [_today_ist(), "Chicken", "4", "16", "2", "1"],
        ]
    )
    tbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)]))
    doc.build([tbl])
    pdf_bytes = buf.getvalue()

    resp = client.post(
        f"/api/restaurants/{rid}/imports",
        headers=headers,
        data={"file": (BytesIO(pdf_bytes), "sheet.pdf")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201, resp.get_json()
    imp = resp.get_json()["import"]
    assert imp["file_type"] == "pdf"
    assert imp["rows"][0]["matched_item_name"] == "Chicken"
    assert imp["rows"][0]["ai_extracted"] is False


def test_scanned_pdf_no_tables_renders_image_and_uses_gemini(client, world, monkeypatch):
    rid = world["restaurants"]["r1"]
    headers = auth_header(world["tokens"]["owner_a"])
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key")

    from reportlab.platypus import Paragraph
    from reportlab.lib.styles import getSampleStyleSheet

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter)
    doc.build([Paragraph("Handwritten stock log scan without table borders", getSampleStyleSheet()["Normal"])])
    pdf_bytes = buf.getvalue()

    monkeypatch.setattr(
        gemini_mod,
        "_call_gemini_vision",
        lambda prompt, image_bytes, mime_type, model_name, api_key: json.dumps(
            {
                "rows": [
                    {
                        "date": _today_ist(),
                        "item": "Chicken",
                        "opening": 6,
                        "delivered": 14,
                        "closing": 2,
                        "wasted": 0,
                    }
                ]
            }
        ),
    )

    resp = client.post(
        f"/api/restaurants/{rid}/imports",
        headers=headers,
        data={"file": (BytesIO(pdf_bytes), "scanned.pdf")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201, resp.get_json()
    imp = resp.get_json()["import"]
    assert imp["file_type"] == "pdf"
    assert imp["rows"][0]["ai_extracted"] is True
    assert imp["rows"][0]["matched_item_name"] == "Chicken"
