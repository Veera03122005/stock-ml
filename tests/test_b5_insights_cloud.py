"""B5 tests: Gemini advice, template fallback, caching, cost exclusion, and cloud config."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from backend.config import _normalize_database_url
from backend.llm.gemini import ADVICE_LABEL, TEMPLATE_ADVICE_LABEL, build_advice_payload, generate_advice
from tests.conftest import auth_header


def test_build_advice_payload_strips_all_cost_fields():
    ctx = build_advice_payload(
        "2026-11-17",
        {
            "predictions": [
                {
                    "item_name": "Chicken",
                    "unit": "kg",
                    "model": "ma7",
                    "predicted_consumption": 35.0,
                    "predicted_waste": 1.5,
                    "prep_less_qty": 1.5,
                    "cost_per_unit": 240.0,
                }
            ],
            "weather": {"temp_max": 30.0, "precipitation": 0.0, "heavy_rain": False},
            "holiday": {"is_holiday": False, "days_to_next_holiday": 5},
        },
        {
            "total_order_value": 9999.0,
            "orders": [
                {
                    "item_name": "Chicken",
                    "unit": "kg",
                    "order_qty": 36.5,
                    "cover_days": 1,
                    "reason": "Covers 1 day",
                    "cost_per_unit": 240.0,
                    "order_value": 8760.0,
                }
            ],
        },
    )
    serialized = str(ctx)
    assert "cost_per_unit" not in serialized
    assert "order_value" not in serialized
    assert "total_order_value" not in serialized


def test_insights_endpoint_template_fallback_and_db_caching(client, world, monkeypatch):
    from datetime import date, timedelta
    from backend.db import SessionLocal
    from backend.models import DailyEntry, Item

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r1 = world["restaurants"]["r1"]
    mgr_h = auth_header(world["tokens"]["mgr1"])
    today = date.fromisoformat(world["today"])
    tomorrow = (today + timedelta(days=1)).isoformat()

    db = SessionLocal()
    try:
        items = db.query(Item).filter(Item.restaurant_id == r1).all()
        for off in range(2, 10):
            d = today - timedelta(days=off)
            for it in items:
                db.add(DailyEntry(
                    restaurant_id=r1, item_id=it.id, entry_date=d,
                    opening=4.0, delivered=20.0, closing=4.0, wasted=0.5, consumption=19.5,
                    status="approved", entered_by=world["users"]["staff1"], entered_by_role="staff",
                    approved_by=world["users"]["mgr1"],
                ))
        db.commit()
    finally:
        db.close()

    resp1 = client.get(f"/api/restaurants/{r1}/insights?date={tomorrow}", headers=mgr_h)
    assert resp1.status_code == 200
    body1 = resp1.get_json()
    assert body1["source"] == "template"
    assert body1["label"] == TEMPLATE_ADVICE_LABEL
    assert len(body1["bullets"]) == 4

    # Second call reads from insights cache even if generate_advice were unavailable
    with patch("backend.routes.insights.generate_advice") as mock_gen:
        resp2 = client.get(f"/api/restaurants/{r1}/insights?date={tomorrow}", headers=mgr_h)
        assert resp2.status_code == 200
        assert resp2.get_json()["text"] == body1["text"]
        assert mock_gen.call_count == 0


def _assert_no_null_or_empty(obj, path="root"):
    if obj is None:
        raise AssertionError(f"Found None at {path}")
    if isinstance(obj, str) and not obj.strip():
        raise AssertionError(f"Found empty string at {path}")
    if isinstance(obj, dict):
        assert len(obj) > 0, f"Found empty dict at {path}"
        for k, v in obj.items():
            _assert_no_null_or_empty(v, f"{path}.{k}")
    elif isinstance(obj, list):
        assert len(obj) > 0, f"Found empty list at {path}"
        for i, v in enumerate(obj):
            _assert_no_null_or_empty(v, f"{path}[{i}]")


def test_gemini_skipped_when_all_not_enough_data_and_no_nulls_in_prompt(client, world, monkeypatch):
    from datetime import date, timedelta
    from backend.db import SessionLocal
    from backend.models import DailyEntry, Item

    r1 = world["restaurants"]["r1"]
    mgr_h = auth_header(world["tokens"]["mgr1"])
    today = date.fromisoformat(world["today"])
    tomorrow = (today + timedelta(days=1)).isoformat()

    # Seed only 3 approved days (< 7 days needed) -> all items remain "not enough data"
    db = SessionLocal()
    try:
        items = db.query(Item).filter(Item.restaurant_id == r1).all()
        for off in range(2, 5):
            d = today - timedelta(days=off)
            for it in items:
                db.add(DailyEntry(
                    restaurant_id=r1, item_id=it.id, entry_date=d,
                    opening=4.0, delivered=20.0, closing=4.0, wasted=0.5, consumption=19.5,
                    status="approved", entered_by=world["users"]["staff1"], entered_by_role="staff",
                    approved_by=world["users"]["mgr1"],
                ))
        db.commit()
    finally:
        db.close()

    monkeypatch.setenv("GEMINI_API_KEY", "fake-live-key")
    with patch("google.genai.Client") as mock_client:
        resp = client.get(f"/api/restaurants/{r1}/insights?date={tomorrow}", headers=mgr_h)
        assert resp.status_code == 200
        assert mock_client.call_count == 0
    body = resp.get_json()
    assert body["source"] == "template"
    assert body["label"] == TEMPLATE_ADVICE_LABEL
    # world already has 1 approved entry on today for Rice + 3 seeded days = 4 of 7
    assert "Not enough history yet: SmartStock needs 7 days of approved entries (4 of 7)" in body["text"]

    # Singular holiday wording check ("1 day" not "1 days")
    hol_1 = generate_advice(
        {
            "for_date": tomorrow,
            "recommended orders": [{"item": "Chicken", "unit": "kg", "quantity": 10, "reason": "Covers 1 day"}],
            "holiday context": {"is holiday": False, "days to next holiday": 1},
        },
        api_key="",
    )
    assert hol_1["source"] == "template"
    assert hol_1["label"] == TEMPLATE_ADVICE_LABEL
    assert "Next holiday in 1 day" in hol_1["text"]
    assert "1 days" not in hol_1["text"]

    # When one item has predictions and another is "not enough data" (plus null weather/holiday fields),
    # build_advice_payload and generate_advice must strip every null/empty field before Gemini call
    ctx = build_advice_payload(
        tomorrow,
        {
            "predictions": [
                {
                    "item_name": "Chicken",
                    "unit": "kg",
                    "model": "ma7",
                    "predicted_consumption": 30.0,
                    "predicted_waste": 1.5,
                    "prep_less_qty": 1.5,
                },
                {
                    "item_name": "Eggs",
                    "unit": "pcs",
                    "model": "none",
                    "predicted_consumption": None,
                    "predicted_waste": None,
                    "prep_less_qty": None,
                },
            ],
            "weather": {"temp_max": None, "precipitation": None, "heavy_rain": False},
            "holiday": {"is_holiday": False, "name": None, "type": "none", "days_to_next_holiday": None},
        },
        {"orders": []},
    )
    _assert_no_null_or_empty(ctx)
    assert [x["item"] for x in ctx["expected demand and prep adjustments"]] == ["Chicken"]
    assert "recommended orders" not in ctx

    fake_resp = SimpleNamespace(
        text="- Stock Chicken normally.\n- Prep 1.5 kg less Chicken.\n- Steady day.\n- Track Eggs daily."
    )
    with patch("google.genai.Client") as mock_client:
        mock_client.return_value.models.generate_content.return_value = fake_resp
        out = generate_advice(ctx, api_key="fake-live-key")
        assert out["source"] == "gemini"
        sent_json = mock_client.return_value.models.generate_content.call_args.kwargs["contents"]
        import json as _json
        _assert_no_null_or_empty(_json.loads(sent_json))


def test_gemini_client_used_when_key_present_and_falls_back_on_error():
    ctx = {
        "for_date": "2026-11-17",
        "orders_to_place": [{"item_name": "Chicken", "unit": "kg", "order_qty": 30.0, "cover_days": 1}],
        "rising_waste_items": [{"item_name": "Chicken", "unit": "kg", "predicted_waste": 1.5, "prep_less_qty": 1.5}],
        "weather": {"temp_max": 31.0, "precipitation": 0.0, "heavy_rain": False},
        "holiday": {"is_holiday": False, "days_to_next_holiday": 4},
    }

    fake_resp = SimpleNamespace(
        text="- Order 30.0 kg Chicken.\n- Prep 1.5 kg less Chicken.\n- Mild dry weather (31.0 C).\n- Check cold storage before closing."
    )
    with patch("google.genai.Client") as mock_client:
        mock_client.return_value.models.generate_content.return_value = fake_resp
        out = generate_advice(ctx, api_key="fake-test-key")
        assert out["source"] == "gemini"
        assert len(out["bullets"]) == 4

    with patch("google.genai.Client", side_effect=RuntimeError("API down")):
        fallback = generate_advice(ctx, api_key="fake-test-key")
        assert fallback["source"] == "template"
        assert len(fallback["bullets"]) == 4


def test_cloud_config_database_url_and_render_yaml():
    assert _normalize_database_url("postgres://user:pw@host:5432/db").startswith("postgresql://")
    render_path = Path(__file__).resolve().parent.parent / "render.yaml"
    assert render_path.is_file()
    content = render_path.read_text(encoding="utf-8")
    assert "backend.app:create_app()" in content
    assert "--workers 1 --threads 4" in content
    assert "DATABASE_URL" in content
    assert "region: singapore" in content
    assert "healthCheckPath: /api/health" in content
    assert "VITE_DEMO_MODE" in content
    for key in ("DEMO_OWNER_PASSWORD", "DEMO_MANAGER_PASSWORD", "DEMO_STAFF_PASSWORD", "CALENDARIFIC_API_KEY", "GEMINI_MODEL"):
        assert key in content


def test_gemini_reads_model_from_config(monkeypatch):
    ctx = {
        "for_date": "2026-11-28",
        "orders_to_place": [{"item_name": "Chicken", "unit": "kg", "order_qty": 30.0, "cover_days": 1}],
        "rising_waste_items": [{"item_name": "Chicken", "unit": "kg", "predicted_waste": 1.5, "prep_less_qty": 1.5}],
        "weather": {"temp_max": 31.0, "precipitation": 0.0, "heavy_rain": False},
        "holiday": {"is_holiday": False, "days_to_next_holiday": 4},
    }
    fake_resp = SimpleNamespace(text="- Order 30 kg Chicken.\n- Prep less.\n- Dry.\n- Rotate.")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    from backend.config import Config
    monkeypatch.setattr(Config, "GEMINI_MODEL", "gemini-2.5-flash")
    with patch("google.genai.Client") as mock_client:
        mock_client.return_value.models.generate_content.return_value = fake_resp
        generate_advice(ctx, api_key="fake-test-key")
        assert mock_client.return_value.models.generate_content.call_args.kwargs["model"] == "gemini-2.5-flash"

    monkeypatch.setenv("GEMINI_MODEL", "gemini-3-flash-preview")
    with patch("google.genai.Client") as mock_client:
        mock_client.return_value.models.generate_content.return_value = fake_resp
        generate_advice(ctx, api_key="fake-test-key")
        assert mock_client.return_value.models.generate_content.call_args.kwargs["model"] == "gemini-3-flash-preview"


def test_production_safety_checks_and_no_startup_seed(tmp_path, monkeypatch):
    import pytest
    from backend.app import create_app
    from backend.config import validate_production_config
    from backend.db import SessionLocal, engine
    from backend.models import User

    monkeypatch.setenv("FLASK_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "prod-strong-secret-key-at-least-32-bytes")
    monkeypatch.setenv("JWT_SECRET", "prod-strong-jwt-secret-at-least-32-bytes")
    monkeypatch.setenv("CORS_ORIGINS", "https://app.smartstock.example")
    monkeypatch.setenv("DEMO_OWNER_PASSWORD", "ProdOwner#2026Strong!")
    monkeypatch.setenv("DEMO_MANAGER_PASSWORD", "ProdMgr#2026Strong!")
    monkeypatch.setenv("DEMO_STAFF_PASSWORD", "ProdStaff#2026Strong!")
    validate_production_config()

    # Wildcard CORS_ORIGINS in production -> raises
    monkeypatch.setenv("CORS_ORIGINS", "*")
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        validate_production_config()
    monkeypatch.setenv("CORS_ORIGINS", "https://app.smartstock.example")

    # Default JWT_SECRET -> raises
    monkeypatch.setenv("JWT_SECRET", "change-me-jwt-secret-key")
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        validate_production_config()
    monkeypatch.setenv("JWT_SECRET", "prod-strong-jwt-secret-at-least-32-bytes")

    # Default DEMO_OWNER_PASSWORD -> raises
    monkeypatch.setenv("DEMO_OWNER_PASSWORD", "DemoOwner123!")
    with pytest.raises(RuntimeError, match="DEMO_OWNER_PASSWORD"):
        validate_production_config()
    monkeypatch.setenv("DEMO_OWNER_PASSWORD", "ProdOwner#2026Strong!")

    # In production mode, create_app skips seed_if_empty()
    db_file = tmp_path / "prod_empty.db"
    create_app({"DATABASE_URL": f"sqlite:///{db_file.as_posix()}"})
    db = SessionLocal()
    try:
        assert db.query(User).count() == 0
    finally:
        db.close()
        SessionLocal.remove()
        engine.dispose()


def test_init_db_enables_rls_on_postgres_only(tmp_path):
    from contextlib import contextmanager
    from backend.db import Base, _make_engine, init_db

    executed_sql: list[str] = []

    class FakeConn:
        def execute(self, stmt):
            executed_sql.append(str(stmt))

    class FakePgEngine:
        dialect = SimpleNamespace(name="postgresql")

        @contextmanager
        def begin(self):
            yield FakeConn()

    pg_eng = FakePgEngine()
    with patch.object(Base.metadata, "create_all") as mock_create:
        init_db(target_engine=pg_eng)
        init_db(target_engine=pg_eng)
        assert mock_create.call_count == 2

    expected_tables = sorted(Base.metadata.tables.keys())
    assert len(expected_tables) >= 11
    for tbl in expected_tables:
        assert f'ALTER TABLE IF EXISTS "{tbl}" ENABLE ROW LEVEL SECURITY' in executed_sql
    assert len(executed_sql) == 2 * len(expected_tables)

    # SQLite runs create_all cleanly without emitting any RLS statements
    from sqlalchemy import event

    sqlite_eng = _make_engine(f"sqlite:///{(tmp_path / 'sqlite_rls_skip.db').as_posix()}")
    sqlite_sql: list[str] = []

    @event.listens_for(sqlite_eng, "before_cursor_execute")
    def _record_sqlite(_conn, _cursor, statement, _params, _ctx, _many):
        sqlite_sql.append(statement)

    try:
        init_db(target_engine=sqlite_eng)
        assert any("CREATE TABLE" in s for s in sqlite_sql)
        assert not any("ROW LEVEL SECURITY" in s.upper() for s in sqlite_sql)
    finally:
        sqlite_eng.dispose()


def test_holiday_classification_word_boundaries_and_diwali_priority(app, monkeypatch):
    from backend.external.holidays import classify_holiday_type, get_holidays_for_year
    from backend.db import SessionLocal

    # "local holiday" must not falsely match "holi"
    assert classify_holiday_type("West Garo Hills local holiday") == ("general", False)
    assert classify_holiday_type("Holi") == ("non_veg_peak", False)
    assert classify_holiday_type("Diwali/Deepavali") == ("non_veg_peak", False)

    fake_resp = {
        "response": {
            "holidays": [
                {"name": "Naraka Chaturdasi", "date": {"iso": "2026-11-08"}, "primary_type": "Restricted Holiday"},
                {"name": "Diwali/Deepavali", "date": {"iso": "2026-11-08"}, "primary_type": "Gazetted Holiday"},
                {"name": "Naraka Chaturdashi", "date": {"iso": "2026-11-08"}, "primary_type": "State Holiday"},
            ]
        }
    }
    monkeypatch.setenv("CALENDARIFIC_API_KEY", "fake-cal-key")
    db = SessionLocal()
    try:
        with patch("backend.external.holidays.requests.get") as mock_get:
            mock_get.return_value.raise_for_status = lambda: None
            mock_get.return_value.json = lambda: fake_resp
            hol = get_holidays_for_year("IN", 2026, db=db)
        assert hol["2026-11-08"]["name"] == "Diwali/Deepavali"
        assert hol["2026-11-08"]["type"] == "non_veg_peak"
        assert hol["2026-11-08"]["source"] == "calendarific"
    finally:
        db.close()


def test_advice_payload_matches_orders_display_rounding_and_invalidation(client, world, monkeypatch):
    from datetime import date, timedelta
    from backend.db import SessionLocal
    from backend.models import DailyEntry, Item

    r1 = world["restaurants"]["r1"]
    owner_h = auth_header(world["tokens"]["owner_a"])
    today = date.fromisoformat(world["today"])
    tomorrow = (today + timedelta(days=1)).isoformat()

    # Add a pcs item (Eggs) and L item (Oil) + seed 8 approved days across Chicken/Rice/Eggs/Oil
    eggs_id = client.post(
        f"/api/restaurants/{r1}/items",
        headers=owner_h,
        json={"name": "Eggs", "unit": "pcs", "shelf_life_days": 7, "delivery_gap_days": 3, "cost_per_unit": 7.0},
    ).get_json()["item"]["id"]
    oil_id = client.post(
        f"/api/restaurants/{r1}/items",
        headers=owner_h,
        json={"name": "Cooking oil", "unit": "L", "shelf_life_days": 90, "delivery_gap_days": 7, "cost_per_unit": 145.0},
    ).get_json()["item"]["id"]

    db = SessionLocal()
    try:
        items = db.query(Item).filter(Item.restaurant_id == r1).all()
        for off in range(2, 10):
            d = today - timedelta(days=off)
            for it in items:
                val = 140.0 if it.unit == "pcs" else (9.25 if it.unit == "L" else 35.3)
                db.add(DailyEntry(
                    restaurant_id=r1, item_id=it.id, entry_date=d,
                    opening=4.0, delivered=val + 4.0, closing=4.0, wasted=1.0, consumption=val,
                    status="approved", entered_by=world["users"]["staff1"], entered_by_role="staff",
                    approved_by=world["users"]["mgr1"],
                ))
        db.commit()
    finally:
        db.close()

    from backend.external import weather as _weather_mod
    monkeypatch.setattr(
        _weather_mod,
        "get_forecast_weather",
        lambda *a, **kw: {tomorrow: {"temp_max": 31.0, "precipitation": 2.5, "heavy_rain": False}},
    )

    orders_resp = client.get(f"/api/restaurants/{r1}/orders?date={tomorrow}", headers=owner_h)
    preds_resp = client.get(f"/api/restaurants/{r1}/predictions?date={tomorrow}", headers=owner_h)
    assert orders_resp.status_code == 200
    assert preds_resp.status_code == 200
    orders_map = {o["item_name"]: o for o in orders_resp.get_json()["orders"]}
    preds_map = {p["item_name"]: p for p in preds_resp.get_json()["predictions"]}

    # Check display rounding: pcs whole integer, L max 1dp, no trailing ".0" in text strings
    assert isinstance(preds_map["Eggs"]["predicted_consumption"], int)
    assert ".0 " not in (preds_map["Eggs"]["prep_less_text"] or "")
    assert ".0 " not in (orders_map["Eggs"]["reason"] or "")

    captured = {}

    def _capture_advice(context, api_key=None):
        captured["ctx"] = context
        return {
            "source": "template",
            "text": "- Test bullet",
            "bullets": ["Test bullet"],
            "label": ADVICE_LABEL,
        }

    with patch("backend.routes.insights.generate_advice", side_effect=_capture_advice) as mock_adv:
        ins1 = client.get(f"/api/restaurants/{r1}/insights?date={tomorrow}", headers=owner_h)
        assert ins1.status_code == 200
        assert mock_adv.call_count == 1

    # Every order quantity in Gemini payload MUST equal the exact value on the Order List screen
    # And plain-language keys must be used (no raw field names like temp_max/precipitation/days_to_next_holiday)
    ctx_str = str(captured["ctx"])
    for raw_key in ("temp_max", "precipitation", "heavy_rain", "days_to_next_holiday", "orders_to_place"):
        assert raw_key not in ctx_str
    assert "max temperature (°C)" in ctx_str
    assert "rain (mm)" in ctx_str
    assert "days to next holiday" in ctx_str

    for line in captured["ctx"]["recommended orders"]:
        assert line["quantity"] == orders_map[line["item"]]["order_qty"]
    for p_line in captured["ctx"]["expected demand and prep adjustments"]:
        assert p_line["expected consumption"] == preds_map[p_line["item"]]["predicted_consumption"]
        assert p_line["reduce prep by"] == preds_map[p_line["item"]]["prep_less_qty"]

    # Saving an entry invalidates cached insight so insights recompute on next call
    save_r = client.post(
        f"/api/restaurants/{r1}/entries",
        headers=owner_h,
        json={
            "entry_date": today.isoformat(),
            "entries": [{"item_id": eggs_id, "opening": 4, "delivered": 100, "closing": 4, "wasted": 0}],
        },
    )
    assert save_r.status_code == 201
    with patch("backend.routes.insights.generate_advice", side_effect=_capture_advice) as mock_adv2:
        ins2 = client.get(f"/api/restaurants/{r1}/insights?date={tomorrow}", headers=owner_h)
        assert ins2.status_code == 200
        assert mock_adv2.call_count == 1


def test_reset_demo_db_purges_non_seed_users_and_restaurants(app):
    from backend.auth.passwords import hash_password
    from backend.db import SessionLocal
    from backend.models import Restaurant, User
    from backend.seed.reset_demo import reset_demo_db

    db = SessionLocal()
    try:
        rogue = User(
            name="Rogue Owner",
            email="rogue.owner@example.com",
            password_hash=hash_password("RoguePass123!"),
            role="owner",
            is_active=True,
        )
        db.add(rogue)
        db.flush()
        rogue_rest = Restaurant(
            owner_id=rogue.id,
            name="Rogue Kitchen",
            city="Hyderabad",
            country_code="IN",
            lat=17.38,
            lon=78.45,
            timezone="Asia/Kolkata",
        )
        db.add(rogue_rest)
        db.commit()
    finally:
        db.close()

    summary = reset_demo_db()
    assert summary["pending_approvals"] == 16
    assert summary["smart_pending_approvals"] == 16
    assert summary["today_entries"] == 0
    emails = {u["email"] for u in summary["remaining_users"]}
    assert "rogue.owner@example.com" not in emails
    assert emails == {
        "demo.owner@smartstock.app",
        "demo.manager@smartstock.app",
        "demo.staff1@smartstock.app",
        "demo.staff2@smartstock.app",
        "demo.manager2@smartstock.app",
        "demo.staff3@smartstock.app",
        "owner.b@smartstock.app",
    }

    db_check = SessionLocal()
    try:
        rest_names = {r.name for r in db_check.query(Restaurant).all()}
        assert rest_names == {"Demo Non-Veg Kitchen", "Demo Smart Kitchen", "Owner B Empty Kitchen"}
    finally:
        db_check.close()


def test_production_hardening_password_min_8_and_login_rate_limit(client, monkeypatch):
    from backend.routes import auth as auth_mod

    auth_mod._LOGIN_ATTEMPTS.clear()

    # In development, 6-char password is allowed
    r_dev = client.post(
        "/api/auth/register",
        json={"name": "Dev Owner", "email": "dev6@example.com", "password": "abc123"},
    )
    assert r_dev.status_code == 201

    # Enable production-only checks (rate limit + min 8 chars)
    monkeypatch.setenv("FLASK_ENV", "production")
    r_short = client.post(
        "/api/auth/register",
        json={"name": "Prod Owner", "email": "prod8@example.com", "password": "abc1234"},
    )
    assert r_short.status_code == 400
    assert "8" in r_short.get_json()["error"]["message"]

    r_ok = client.post(
        "/api/auth/register",
        json={"name": "Prod Owner", "email": "prod8@example.com", "password": "abc12345"},
    )
    assert r_ok.status_code == 201

    try:
        for _ in range(10):
            bad = client.post(
                "/api/auth/login",
                json={"email": "prod8@example.com", "password": "wrong-password"},
            )
            assert bad.status_code == 401
        blocked = client.post(
            "/api/auth/login",
            json={"email": "prod8@example.com", "password": "wrong-password"},
        )
        assert blocked.status_code == 429
        assert blocked.get_json()["error"]["code"] == "RATE_LIMITED"
    finally:
        auth_mod._LOGIN_ATTEMPTS.clear()


def test_postgres_engine_pool_settings_and_sequence_reset(app):
    from sqlalchemy import text
    from backend.db import SessionLocal, _make_engine, _sqlalchemy_url, engine, reset_postgres_sequences
    from backend.models import User
    from backend.auth.passwords import hash_password

    raw = "postgres://postgres.abc:secret@aws-0-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=require"
    sa_url = _sqlalchemy_url(raw)
    assert sa_url.startswith("postgresql+psycopg2://")
    assert sa_url.endswith("?sslmode=require")

    eng = _make_engine(raw)
    try:
        assert eng.pool.size() == 5
        assert eng.pool._max_overflow == 2
        assert eng.pool._recycle == 280
        assert eng.pool._pre_ping is True
    finally:
        eng.dispose()

    # Explicit-ID insert + reset_postgres_sequences() must avoid duplicate-key errors on next auto-ID insert
    db = SessionLocal()
    try:
        db.add(
            User(
                id=500,
                name="Explicit User",
                email="explicit500@example.com",
                password_hash=hash_password("TestPass123!"),
                role="owner",
                is_active=True,
            )
        )
        db.commit()
    finally:
        db.close()

    reset_count = reset_postgres_sequences()
    if engine.dialect.name == "postgresql":
        assert reset_count >= 10
    else:
        assert reset_count == 0

    db2 = SessionLocal()
    try:
        u_next = User(
            name="Next Auto User",
            email="nextauto@example.com",
            password_hash=hash_password("TestPass123!"),
            role="owner",
            is_active=True,
        )
        db2.add(u_next)
        db2.commit()
        assert int(u_next.id) > 500
    finally:
        db2.close()


def test_seed_cloud_validation_and_confirmation(capsys):
    import pytest
    from backend.seed.seed_cloud import run_cloud_seed, validate_cloud_database_url

    with pytest.raises(ValueError, match="sqlite://"):
        validate_cloud_database_url("sqlite:///smartstock.db")

    norm, host, db_name = validate_cloud_database_url(
        "postgres://postgres.xyz:SuperSecretPass@aws-0-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=require"
    )
    assert norm.startswith("postgresql://")
    assert host == "aws-0-ap-south-1.pooler.supabase.com"
    assert db_name == "postgres"

    with pytest.raises(RuntimeError, match="RESET CLOUD"):
        run_cloud_seed(
            "postgresql://postgres:SuperSecretPass@db.example.com:5432/smartstock",
            confirmation="no",
        )
    out = capsys.readouterr().out
    assert "SuperSecretPass" not in out
    assert "db.example.com" in out


def test_gemini_fallback_logging_and_health_endpoint(client, monkeypatch, caplog):
    import logging
    from backend.llm.gemini import reset_gemini_status_cache

    reset_gemini_status_cache()
    caplog.set_level(logging.WARNING, logger="backend.llm.gemini")

    ctx = {
        "for_date": "2026-11-30",
        "orders_to_place": [{"item_name": "Chicken", "unit": "kg", "order_qty": 30.0, "cover_days": 1}],
        "rising_waste_items": [{"item_name": "Chicken", "unit": "kg", "predicted_waste": 1.5, "prep_less_qty": 1.5}],
    }

    # Missing key logs 'missing key' without leaking secrets and reports fallback:missing key on /api/health
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    out_missing = generate_advice(ctx, api_key="")
    assert out_missing["source"] == "template"
    assert "missing key" in caplog.text

    h_missing = client.get("/api/health")
    assert h_missing.status_code == 200
    assert h_missing.get_json()["gemini"] == "fallback:missing key"

    # Quota 429 exception logs 'quota' without exposing API key and /api/health reflects fallback:quota
    caplog.clear()
    reset_gemini_status_cache()
    fake_secret = "AIzaSySecretKeyNeverPrintThisValue"
    monkeypatch.setenv("GEMINI_API_KEY", fake_secret)
    with patch(
        "google.genai.Client",
        side_effect=RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded"),
    ):
        out_quota = generate_advice(ctx)
        assert out_quota["source"] == "template"
    assert "quota" in caplog.text
    assert fake_secret not in caplog.text

    h_quota = client.get("/api/health")
    assert h_quota.status_code == 200
    assert h_quota.get_json()["gemini"] == "fallback:quota"
    assert fake_secret not in h_quota.get_data(as_text=True)

    # Valid mocked client reports ok on /api/health and gemini source
    reset_gemini_status_cache()
    fake_resp = SimpleNamespace(
        text="- Order 30 kg Chicken.\n- Prep 1.5 kg less Chicken.\n- Steady weather.\n- Monitor closing stock."
    )
    with patch("google.genai.Client") as mock_client:
        mock_client.return_value.models.get.return_value = SimpleNamespace(name="models/gemini-3-flash-preview")
        mock_client.return_value.models.generate_content.return_value = fake_resp
        out_ok = generate_advice(ctx)
        assert out_ok["source"] == "gemini"
        h_ok = client.get("/api/health")
        assert h_ok.status_code == 200
        h_body = h_ok.get_json()
        assert h_body["gemini"] == "ok"
        assert h_body["db_dialect"] in ("sqlite", "postgresql")
        assert h_body["models"] == {
            "consumption": True,
            "waste": True,
            "order_z_policy": True,
        }
        assert h_body["version"]


def test_render_readiness_health_503_and_apk_cors_origin(tmp_path, monkeypatch):
    from backend.app import create_app
    from backend.config import validate_production_config
    from backend.db import SessionLocal, engine

    monkeypatch.setenv("FLASK_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "prod-strong-secret-key-at-least-32-bytes")
    monkeypatch.setenv("JWT_SECRET", "prod-strong-jwt-secret-at-least-32-bytes")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost,https://smartstock-ai.onrender.com")
    monkeypatch.setenv("DEMO_OWNER_PASSWORD", "ProdOwner#2026Strong!")
    monkeypatch.setenv("DEMO_MANAGER_PASSWORD", "ProdMgr#2026Strong!")
    monkeypatch.setenv("DEMO_STAFF_PASSWORD", "ProdStaff#2026Strong!")
    validate_production_config()

    render_yaml = (Path(__file__).resolve().parent.parent / "render.yaml").read_text(encoding="utf-8")
    assert "DEVICE_OFFLINE_MINUTES" in render_yaml
    assert "PUBLIC_DEVICE_URL" in render_yaml
    assert "init_db()" in render_yaml
    assert "seed_demo" not in render_yaml

    db_file = tmp_path / "prod_cors_health.db"
    prod_app = create_app({"DATABASE_URL": f"sqlite:///{db_file.as_posix()}"})
    try:
        tc = prod_app.test_client()
        ok_resp = tc.get("/api/health", headers={"Origin": "http://localhost"})
        assert ok_resp.status_code == 200
        assert ok_resp.headers.get("Access-Control-Allow-Origin") == "http://localhost"
        body = ok_resp.get_json()
        assert body["status"] == "ok"
        assert body["db_dialect"] == "sqlite"
        assert set(body["models"].keys()) == {"consumption", "waste", "order_z_policy"}

        with patch("backend.app.check_db_health", return_value=False):
            fail_resp = tc.get("/api/health")
            assert fail_resp.status_code == 503
            assert fail_resp.get_json()["status"] == "degraded"
            assert fail_resp.get_json()["db"] == "error"
    finally:
        SessionLocal.remove()
        engine.dispose()
