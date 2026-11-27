# SmartStock AI — Repository Audit Report

Audited strictly against `PLAN.md` and `docs/API_CONTRACT.md` with zero modifications to code, data, or configuration.

---

## 1. ENVIRONMENT

- **OS:** `Windows-11-10.0.26300-SP0`
- **Python:** `3.12.10 (tags/v3.12.10:0cc8128, Apr  8 2025, 12:21:36) [MSC v.1943 64 bit (AMD64)]`
- **Node:** `v24.15.0`
- **Git branch:** `* master`
- **Last 10 commits (`git log --oneline -10`):**
  ```text
  60bfaed Phase 1: scaffold repo layout, models, /api/health, and frozen API contract
  ```
  *(Note: Only 1 commit exists on `master`; Agent B and Agent C changes are currently uncommitted in the working tree.)*

- **Installed Python packages (`pip list | findstr /i "flask sqlalchemy xgboost scikit pandas jwt bcrypt psycopg genai"`):**
  ```text
  bcrypt             5.0.0
  Flask              3.1.3
  flask-cors         6.0.5
  Flask-Limiter      4.1.1
  Flask-Login        0.6.3
  Flask-SQLAlchemy   3.1.1
  Flask-WTF          1.3.0
  google-genai       3.0.0
  pandas             3.0.5
  psycopg2-binary    2.9.12
  PyJWT              2.13.0
  scikit-learn       1.9.0
  SQLAlchemy         2.1.8
  xgboost            3.4.1
  ```

- **Repo tree (3 levels deep, excluding `node_modules`, `.venv`, `dist`, `.git`, `__pycache__`, `.pytest_cache`):**
  ```text
  mlstock/
    .env.example
    .gitignore
    Makefile
    PLAN.md
    README.md
    render.yaml
    requirements.txt
    smartstock.db
    backend/
      __init__.py
      app.py
      config.py
      db.py
      models.py
      auth/
        __init__.py
        access.py
        jwt.py
        passwords.py
      external/
        __init__.py
      llm/
        __init__.py
        gemini.py
      ml/
        __init__.py
      routes/
        __init__.py
        auth.py
        entries.py
        insights.py
        items.py
        orders.py
        predictions.py
        reports.py
        restaurants.py
        users.py
      seed/
        __init__.py
    config/
      festivals_fallback.yaml
    docs/
      API_CONTRACT.md
      ASSUMPTIONS.md
      DEMO.md
    frontend/
      .gitkeep
      index.html
      package-lock.json
      package.json
      postcss.config.js
      tailwind.config.js
      tsconfig.json
      vite.config.ts
      src/
        App.tsx
        index.css
        main.tsx
        types.ts
        api/
        components/
        context/
        lib/
        pages/
    mobile/
      .gitkeep
      capacitor.config.json
      package-lock.json
      package.json
      android/
        .gitignore
        build.gradle
        capacitor.settings.gradle
        gradle.properties
        gradlew
        gradlew.bat
        settings.gradle
        variables.gradle
        .gradle/
        app/
        build/
        capacitor-cordova-android-plugins/
        gradle/
    models_store/
      .gitkeep
    results/
      charts/
        .gitkeep
      tables/
        .gitkeep
    tests/
      .gitkeep
      conftest.py
      test_access_matrix.py
      test_b2_crud.py
      test_b4_predictions_orders_reports.py
      test_b5_insights_cloud.py
      test_entries.py
      test_isolation.py
      fixtures/
        __init__.py
        sample_data.py
  ```

---

## 2. PHASE STATUS TABLE

| Phase | Status | Evidence | Missing vs Accept Criteria |
|---|---|---|---|
| **Phase 1** | **Partial** | `Makefile`, `.env.example`, `backend/models.py`, `backend/app.py:68`, `docs/API_CONTRACT.md`; git commit `60bfaed`; 11 tables exist in `smartstock.db`; `/api/health` returns `200 {"db": "ok", "status": "ok"}`. | GNU `make` is not installed on Windows, so `make setup` itself cannot be invoked via `make` on this host (its underlying Python commands succeeded). |
| **A1** | **Not started** | `backend/external/` contains only `__init__.py`; `config/festivals_fallback.yaml` has `IN: []`. | `backend/external/geocode.py`, `weather.py`, `holidays.py` NOT FOUND; 200-day archive weather & festival fallback data missing. |
| **A2** | **Not started** | `backend/seed/` contains only `__init__.py`; `smartstock.db` has `DEMO_RESTAURANT: []`. | `backend/seed/demo.py` and `docs/DATASET.md` NOT FOUND; 8 items × 200 days synthetic dataset and Test Owner B not seeded. |
| **A3** | **Not started** | `backend/ml/` contains only `__init__.py`; `models_store/` contains only `.gitkeep`. | `features.py`, `forecast.py`, `waste.py`, `train.py`, `tests/test_ml_no_leakage.py`, and `.joblib` models NOT FOUND. |
| **A4** | **Not started** | `backend/ml/orders.py` NOT FOUND; `tests/test_orders.py` NOT FOUND. (Note: Agent B placed a fallback formula in `backend/routes/orders.py:36-116`). | `backend/ml/orders.py` and 3 hand-calculated unit tests in `tests/test_orders.py` missing. |
| **A5** | **Not started** | `results/tables/` and `results/charts/` contain only `.gitkeep`; `results/RESULTS.md` NOT FOUND. | `backend/ml/evaluate.py`, `charts.py`, CSV tables, 300 dpi PNG charts, `RESULTS.md`, and reproducibility check (`make clean data train results` twice) missing. |
| **B1** | **Complete** | `backend/auth/{passwords.py,jwt.py,access.py}`, `backend/routes/auth.py`, `tests/test_access_matrix.py` (3/3 PASSED), `tests/test_isolation.py` (5/5 PASSED). | None — `pytest -v tests/test_access_matrix.py tests/test_isolation.py` passed 8/8. |
| **B2** | **Complete** | `backend/routes/{restaurants.py,items.py,users.py}`, `tests/test_b2_crud.py` (3/3 PASSED). | None — geocode caching/disambiguation, item validation, and manager-cannot-create-manager/other-restaurant-staff 403 checks pass. |
| **B3** | **Complete** | `backend/routes/{entries.py,reports.py}`, `tests/test_entries.py` (3/3 PASSED). | None — negative consumption rejected, >5% opening warning, staff same-day/unapproved edit rules, approval lock, mandatory-reason correction + `audit_log` pass. |
| **B4** | **Partial** | `backend/routes/{predictions.py,orders.py,reports.py}`, `tests/test_b4_predictions_orders_reports.py` (2/2 PASSED). | Accept tests pass (no cost keys for Manager; cold-start `"Not enough data yet"`), and A3/A4 import hooks exist (`predictions.py:25`, `orders.py:39`), but live `xgb_pooled` and real `weather`/`holiday` payloads await A1/A3/A4 (`predictions.py:150-161` returns `None`/`False` stubs). |
| **B5** | **Partial** | `backend/llm/gemini.py`, `backend/routes/insights.py`, `backend/app.py:22-37` (`seed_if_empty`), `backend/config.py:11-15`, `render.yaml`, `tests/test_b5_insights_cloud.py` (4/4 PASSED). | Accept criterion *"the cloud URL logs in as the demo owner and shows predictions"* is NOT VERIFIED: no live Render deployment or Postgres instance exists, and `backend/seed/demo.py` does not exist yet. |
| **C1** | **Complete** | `frontend/src/{App.tsx,components/AppShell.tsx,context/AuthContext.tsx,api/mocks.ts,pages/{LoginPage,RegisterPage,ProfilePage}.tsx}`; `npm run build` passes; 390×844 browser check passed across Login/Owner/Manager/Staff. | None. |
| **C2** | **Partial** | `frontend/src/pages/{DailyEntryPage,MyEntriesPage,ApprovalsPage,PredictionsPage,OrdersPage,OverviewPage,HistoryPage,ItemsPage,PeoplePage,RestaurantsPage,EvaluationPage}.tsx`; `client.ts:39` defaults `memUseMocks = false` against `http://localhost:5000`; `npm run build` passes; live E2E verified Owner flow. | `EvaluationPage` and `xgb_pooled` prediction views could only be exercised in empty/cold-start states against live backend because A2/A3/A5 do not exist yet; live browser E2E was run for Owner (not Manager/Staff live flows). |
| **C3** | **Complete** | `mobile/capacitor.config.json`, `mobile/android/app/src/main/AndroidManifest.xml:5` (`usesCleartextTraffic="true"`), `frontend/src/pages/LoginPage.tsx:148-193` (API base URL saved via `@capacitor/preferences`), `mobile/android/app/build/outputs/apk/debug/app-debug.apk` (`3,977,313` bytes). | Not installed/executed on a physical Android device or emulator during this audit; `README` build command still lists `./gradlew` while AGP was bumped to `8.13.0` + Gradle `9.1.0` for local JDK 25 compatibility. |
| **C4** | **Complete** | `README.md` (5-command setup, Mermaid diagram, Gemini key, LAN IP, cloud notes, synthetic-data disclaimer), `docs/DEMO.md` (4-minute script). | `README.md` cloud URL uses placeholder `https://<your-render-service>.onrender.com` since no live Render service is deployed. |

---

## 3. TEST RESULTS (raw)

### Full `pytest -v` output
```text
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- C:\Users\Veera\AppData\Local\Programs\Python\Python312\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\Veera\Downloads\mlstock
plugins: anyio-4.14.2, mock-3.17.0
collecting ... collected 20 items

tests/test_access_matrix.py::test_access_matrix_public_and_auth_routes PASSED [  5%]
tests/test_access_matrix.py::test_access_matrix_restaurant_scoped_routes PASSED [ 10%]
tests/test_access_matrix.py::test_access_matrix_user_creation_roles PASSED [ 15%]
tests/test_b2_crud.py::test_geocode_and_restaurant_creation_with_cache_and_disambiguation PASSED [ 20%]
tests/test_b2_crud.py::test_items_crud_and_validation PASSED             [ 25%]
tests/test_b2_crud.py::test_users_creation_hierarchy_and_patch PASSED    [ 30%]
tests/test_b4_predictions_orders_reports.py::test_new_restaurant_shows_not_enough_data_yet PASSED [ 35%]
tests/test_b4_predictions_orders_reports.py::test_predictions_orders_and_reports_with_cost_redaction PASSED [ 40%]
tests/test_b5_insights_cloud.py::test_build_advice_payload_strips_all_cost_fields PASSED [ 45%]
tests/test_b5_insights_cloud.py::test_insights_endpoint_template_fallback_and_db_caching PASSED [ 50%]
tests/test_b5_insights_cloud.py::test_gemini_client_used_when_key_present_and_falls_back_on_error PASSED [ 55%]
tests/test_b5_insights_cloud.py::test_cloud_config_database_url_and_render_yaml PASSED [ 60%]
tests/test_entries.py::test_bulk_save_computes_consumption_warns_mismatch_and_rejects_negative PASSED [ 65%]
tests/test_entries.py::test_get_entries_returns_items_meta_and_filters_staff_to_own PASSED [ 70%]
tests/test_entries.py::test_staff_edit_restrictions_and_manager_approval_plus_correction_audit PASSED [ 75%]
tests/test_isolation.py::test_owner_a_cannot_access_owner_b_restaurant_or_resources PASSED [ 80%]
tests/test_isolation.py::test_manager_in_restaurant_1_cannot_touch_restaurant_2_under_same_owner PASSED [ 85%]
tests/test_isolation.py::test_staff_entry_isolation_and_edit_windows PASSED [ 90%]
tests/test_isolation.py::test_cost_fields_never_appear_for_manager PASSED [ 95%]
tests/test_isolation.py::test_deactivated_user_blocked_everywhere PASSED [100%]

============================== warnings summary ===============================
..\..\AppData\Local\Programs\Python\Python312\Lib\site-packages\anyio\pytest_plugin.py:14
  C:\Users\Veera\AppData\Local\Programs\Python\Python312\Lib\site-packages\anyio\pytest_plugin.py:14: PytestRemovedIn10Warning: _pytest.python.CallSpec2 has been renamed to CallSpec.
  The CallSpec2 alias will be removed in pytest 10.
  Update imports to use CallSpec instead.
  See https://docs.pytest.org/en/stable/deprecations.html#callspec2-renamed
    from _pytest.python import CallSpec2

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================= 20 passed, 1 warning in 12.41s ========================
```

### `pytest -v tests/test_access_matrix.py tests/test_isolation.py` output
```text
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- C:\Users\Veera\AppData\Local\Programs\Python\Python312\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\Veera\Downloads\mlstock
plugins: anyio-4.14.2, mock-3.17.0
collecting ... collected 8 items

tests/test_access_matrix.py::test_access_matrix_public_and_auth_routes PASSED [ 12%]
tests/test_access_matrix.py::test_access_matrix_restaurant_scoped_routes PASSED [ 25%]
tests/test_access_matrix.py::test_access_matrix_user_creation_roles PASSED [ 37%]
tests/test_isolation.py::test_owner_a_cannot_access_owner_b_restaurant_or_resources PASSED [ 50%]
tests/test_isolation.py::test_manager_in_restaurant_1_cannot_touch_restaurant_2_under_same_owner PASSED [ 62%]
tests/test_isolation.py::test_staff_entry_isolation_and_edit_windows PASSED [ 75%]
tests/test_isolation.py::test_cost_fields_never_appear_for_manager PASSED [ 87%]
tests/test_isolation.py::test_deactivated_user_blocked_everywhere PASSED [100%]

============================== warnings summary ===============================
..\..\AppData\Local\Programs\Python\Python312\Lib\site-packages\anyio\pytest_plugin.py:14
  C:\Users\Veera\AppData\Local\Programs\Python\Python312\Lib\site-packages\anyio\pytest_plugin.py:14: PytestRemovedIn10Warning: _pytest.python.CallSpec2 has been renamed to CallSpec.
  The CallSpec2 alias will be removed in pytest 10.
  Update imports to use CallSpec instead.
  See https://docs.pytest.org/en/stable/deprecations.html#callspec2-renamed
    from _pytest.python import CallSpec2

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================= 8 passed, 1 warning in 7.03s ========================
```

### Empty, skipped, or missing test files
- All 6 existing test files (`test_access_matrix.py`, `test_b2_crud.py`, `test_b4_predictions_orders_reports.py`, `test_b5_insights_cloud.py`, `test_entries.py`, `test_isolation.py`) have active passing assertions (0 skipped, 0 empty).
- Missing from `PLAN.md` Section 6: `tests/test_ml_no_leakage.py` (**NOT FOUND**), `tests/test_orders.py` (**NOT FOUND**).

---

## 4. API CONTRACT vs CODE

| Route in `docs/API_CONTRACT.md` | Exists in Code? (`file:line`) | Roles Enforced in Code? | Restaurant Access Check Applied? | Cost Redaction Applied? |
|---|---|---|---|---|
| `GET /api/health` | `backend/app.py:68` | Yes (public) | N/A | N/A |
| `POST /api/auth/register` | `backend/routes/auth.py:32` | Yes (public; forces `role="owner"` at `:55`) | N/A | N/A |
| `POST /api/auth/login` | `backend/routes/auth.py:76` | Yes (public; checks `is_active` at `:89`) | Yes (`get_accessible_restaurants` `:92`) | N/A |
| `GET /api/me` | `backend/routes/auth.py:106` | Yes (`@require_auth` `:107`) | Yes (`get_accessible_restaurants` `:110`) | N/A |
| `PATCH /api/me` | `backend/routes/auth.py:123` | Yes (`@require_auth` `:124`) | N/A (self only) | N/A |
| `GET /api/geocode` | `backend/routes/restaurants.py:100` | Yes (`@require_role("owner")` `:101`) | N/A | N/A |
| `GET /api/restaurants` | `backend/routes/restaurants.py:111` | Yes (`@require_role("owner")` `:112`) | Yes (`owner_id == current_user.id` `:116`) | N/A |
| `POST /api/restaurants` | `backend/routes/restaurants.py:123` | Yes (`@require_role("owner")` `:124`) | Yes (`owner_id=g.current_user.id` `:165`) | N/A |
| `GET /api/restaurants/{rid}` | `backend/routes/restaurants.py:189` | Yes (`@require_role("owner", "manager")` `:190`) | Yes (`@require_restaurant_access("rid")` `:191`) | N/A |
| `PUT /api/restaurants/{rid}` | `backend/routes/restaurants.py:196` | Yes (`@require_role("owner")` `:197`) | Yes (`@require_restaurant_access("rid")` `:198`) | N/A |
| `GET /api/restaurants/{rid}/items` | `backend/routes/items.py:31` | Yes (`@require_role("owner", "manager")` `:32`) | Yes (`@require_restaurant_access("rid")` `:33`) | Yes (`redact_costs` `:41`) |
| `POST /api/restaurants/{rid}/items` | `backend/routes/items.py:44` | Yes (`@require_role("owner")` `:45`) | Yes (`@require_restaurant_access("rid")` `:46`) | N/A (Owner only) |
| `PUT /api/restaurants/{rid}/items/{item_id}` | `backend/routes/items.py:95` | Yes (`@require_role("owner")` `:96`) | Yes (`@require_restaurant_access("rid")` `:97`) | N/A (Owner only) |
| `GET /api/restaurants/{rid}/users` | `backend/routes/users.py:34` | Yes (`@require_role("owner", "manager")` `:35`; manager filtered to staff `:43-44`) | Yes (`@require_restaurant_access("rid")` `:36`) | N/A |
| `POST /api/restaurants/{rid}/users` | `backend/routes/users.py:49` | Yes (`@require_role("owner", "manager")` `:50`; manager blocked from `"manager"` `:57-58`) | Yes (`@require_restaurant_access("rid")` `:51`) | N/A |
| `PATCH /api/users/{uid}` | `backend/routes/users.py:106` | Yes (`@require_auth` `:107`; staff blocked `:110-111`; manager restricted `:132-142`) | Yes (owner check `:129-131`; manager same-restaurant `:133-136`) | N/A |
| `GET /api/restaurants/{rid}/entries` | `backend/routes/entries.py:104` | Yes (`@require_role("owner", "manager", "staff")` `:105`; staff own-only `:113-114`) | Yes (`@require_restaurant_access("rid")` `:106`) | Yes (no cost keys serialized `:43-75`) |
| `POST /api/restaurants/{rid}/entries` | `backend/routes/entries.py:171` | Yes (`@require_role("owner", "manager", "staff")` `:172`) | Yes (`@require_restaurant_access("rid")` `:173`) | Yes (no cost keys serialized `:43-75`) |
| `PUT /api/entries/{eid}` | `backend/routes/entries.py:304` | Yes (`@require_auth` `:305`; staff window `:328-334`) | Yes (`owner_id` / `membership.restaurant_id` `:316-326`) | Yes (no cost keys serialized `:43-75`) |
| `POST /api/restaurants/{rid}/entries/approve` | `backend/routes/entries.py:426` | Yes (`@require_role("owner", "manager")` `:427`) | Yes (`@require_restaurant_access("rid")` `:428`) | N/A |
| `GET /api/restaurants/{rid}/predictions` | `backend/routes/predictions.py:166` | Yes (`@require_role("owner", "manager")` `:167`) | Yes (`@require_restaurant_access("rid")` `:168`) | Yes (cost/internal keys stripped `:182-197`) |
| `GET /api/restaurants/{rid}/orders` | `backend/routes/orders.py:119` | Yes (`@require_role("owner", "manager")` `:120`) | Yes (`@require_restaurant_access("rid")` `:121`) | Yes (`redact_costs` `:133`) |
| `GET /api/restaurants/{rid}/insights` | `backend/routes/insights.py:32` | Yes (`@require_role("owner", "manager")` `:33`) | Yes (`@require_restaurant_access("rid")` `:34`) | Yes (`build_advice_payload` strips costs `gemini.py:86`) |
| `GET /api/restaurants/{rid}/reports/summary` | `backend/routes/reports.py:58` | Yes (`@require_role("owner", "manager")` `:59`) | Yes (`@require_restaurant_access("rid")` `:60`) | Yes (`redact_costs` `:150`) |
| `GET /api/restaurants/{rid}/audit` | `backend/routes/reports.py:153` | Yes (`@require_role("owner", "manager")` `:154`) | Yes (`@require_restaurant_access("rid")` `:155`) | N/A |
| `GET /api/evaluation` | `backend/routes/reports.py:194` | Yes (`@require_role("owner")` `:195`) | N/A (global owner paper metrics) | N/A (Owner only) |
| `GET /api/evaluation/charts/<path:filename>` | `backend/routes/reports.py:236` | Yes (`@require_role("owner")` `:237`) | N/A | N/A (Owner only) |

### Routes in code NOT in `docs/API_CONTRACT.md`
- `GET /` (`backend/app.py:82`): serves `frontend/dist/index.html` (or JSON service descriptor when `frontend/dist` is absent).
- SPA 404 fallback in `@app.errorhandler(404)` (`backend/app.py:88-96`): serves static files or `index.html` for non-`/api/` paths when `frontend/dist` exists.

### Live `/api/health` Request Output
```text
HEALTH_STATUS: 200
HEALTH_BODY: {
  "db": "ok",
  "status": "ok"
}
```

---

## 5. ROLES AND ISOLATION (evidence from code and tests)

1. **Owner register only creates Owner role:**
   - Code: `backend/routes/auth.py:51-58` hardcodes `role="owner"` regardless of request body.
   - Test: `tests/test_access_matrix.py:24` (`assert reg.get_json()["user"]["role"] == "owner"`).
2. **Owner creates managers; manager creates staff only in own restaurant:**
   - Code: `backend/routes/users.py:50-58` (`@require_role("owner", "manager")`, `@require_restaurant_access("rid")`, returns `403` if `g.current_user.role == "manager" and role != "staff"`). `patch_user` (`backend/routes/users.py:132-142`) restricts managers to `staff` in `g.current_membership.restaurant_id`.
   - Test: `tests/test_access_matrix.py:100-128`, `tests/test_b2_crud.py:114-160`.
3. **Manager and staff restricted to exactly one assigned restaurant:**
   - Schema: `backend/models.py:72-86` (`RestaurantMember` has `user_id` as `primary_key=True`, enforcing at most 1 restaurant row per user).
   - Code: `backend/auth/access.py:87-95` (`get_accessible_restaurants` queries `.first()`) and `backend/auth/access.py:181-187` (`require_restaurant_access` checks `membership.restaurant_id != restaurant.id`).
   - Test: `tests/test_isolation.py:31-52` (Manager 1 blocked `403` on Restaurant 2 under same Owner A) and `:55-61` (Staff 1 blocked `403` on Restaurant 2).
4. **Staff cannot call prediction, order, approval or report endpoints:**
   - Code: `@require_role("owner", "manager")` on `backend/routes/predictions.py:167`, `orders.py:120`, `entries.py:427` (approve), `insights.py:33`, `reports.py:59` (summary), `reports.py:154` (audit), and `@require_role("owner")` on `reports.py:195`.
   - Test: `tests/test_access_matrix.py:76-82, 92-95` verifies Staff receives `403` on all of these.
5. **Staff edit only own entry, same day, before approval:**
   - Code: `backend/routes/entries.py:328-334` checks `entry.entered_by != user.id`, `entry.status != "submitted"`, and `entry.entry_date != _today_in_tz(restaurant.timezone)` (each returns `403`). On bulk `POST`, overwriting an existing entry checks `existing.status == "approved"` (`409` at `:249`) and staff own/today (`403` at `:256-264`).
   - Test: `tests/test_isolation.py:63-65`, `tests/test_entries.py:67-93`.
6. **Correction after approval requires a reason and writes `audit_log`:**
   - Code: `backend/routes/entries.py:356-400` rejects blank/missing `reason` with `400` (`REASON_REQUIRED`), inserts `EntryCorrection` (`:372-382`) and `AuditLog(action="entry_corrected")` (`:383-400`) for each changed field.
   - Test: `tests/test_entries.py:95-117`.
7. **Cost fields never returned to Manager or Staff:**
   - Code: `backend/auth/access.py:14-23, 47-59` (`redact_costs` strips `cost_per_unit`, `order_value`, `total_order_value`, `food_cost`, `waste_cost`, `total_cost` for any `role != "owner"`), applied in `items.py:41`, `orders.py:133`, `reports.py:150`, and cost-stripped in `predictions.py:182-197` & `llm/gemini.py:18-30, 86`.
   - Test: `tests/test_access_matrix.py:89-96`, `tests/test_isolation.py:68-86`, `tests/test_b4_predictions_orders_reports.py:86-105`, `tests/test_b5_insights_cloud.py:11-44`.
8. **Owner A cannot access Owner B data:**
   - Code: `backend/auth/access.py:173-179` (`if restaurant.owner_id != user.id: return 403`), `backend/routes/users.py:129-131`, `backend/routes/entries.py:316-318`.
   - Test: `tests/test_isolation.py:6-28` asserts `403` across all Owner B endpoints, members, and entries.

---

## 6. DATA AND ML

- **Database row counts (`smartstock.db`):**
  ```text
  TABLE users: 1
  TABLE restaurants: 1
  TABLE restaurant_members: 0
  TABLE items: 2
  TABLE daily_entries: 2
  TABLE predictions: 4
  TABLE external_cache: 1
  ```
- **Demo restaurant (`Demo Non-Veg Kitchen`):**
  - `DEMO_RESTAURANT: []` — **NOT FOUND** in `smartstock.db` (`backend/seed/demo.py` does not exist yet). The 1 restaurant present is `(1, 'My Biryani House', 'Hyderabad')` created during the live frontend E2E test (`2` items, `2` daily entries).
  - Number of days/items, date range, consumption identity violations, and negative consumption count for the demo restaurant: **COULD NOT VERIFY** because `Demo Non-Veg Kitchen` and `backend/seed/demo.py` do not exist.
- **Trained model files in `models_store/`:**
  - **NONE** (directory contains only `.gitkeep`, size `0` bytes).
- **One prediction for the demo restaurant (day after last entry):**
  - **COULD NOT VERIFY** — `Demo Non-Veg Kitchen` is not seeded and `backend/ml/forecast.py` does not exist (`backend/ml/` has only `__init__.py`).
- **Order engine output for the demo restaurant (same date):**
  - **COULD NOT VERIFY** — `Demo Non-Veg Kitchen` is not seeded and `backend/ml/orders.py` does not exist.
- **No-leakage test (`tests/test_ml_no_leakage.py`):**
  - **NOT FOUND**.
- **`results/tables` and `results/charts`:**
  - **NONE YET** (each directory contains only `.gitkeep`, size `0` bytes).

---

## 7. FRONTEND AND MOBILE

- **Frontend routes & role reachability (`frontend/src/App.tsx:53-147` and `frontend/src/components/AppShell.tsx:30-43`):**

| Route | Component | Roles Allowed (`RoleRoute`) |
|---|---|---|
| `/login` | `LoginPage` | Public |
| `/register` | `RegisterPage` | Public |
| `/overview` | `OverviewPage` | `owner` |
| `/entry` | `DailyEntryPage` | `owner`, `manager`, `staff` |
| `/my-entries` | `MyEntriesPage` | `staff` |
| `/approvals` | `ApprovalsPage` | `owner`, `manager` |
| `/predictions` | `PredictionsPage` | `owner`, `manager` |
| `/orders` | `OrdersPage` | `owner`, `manager` |
| `/items` | `ItemsPage` | `owner` |
| `/people` | `PeoplePage` | `owner`, `manager` |
| `/restaurants` | `RestaurantsPage` | `owner` |
| `/history` | `HistoryPage` | `manager` |
| `/evaluation` | `EvaluationPage` | `owner` |
| `/profile` | `ProfilePage` | `owner`, `manager`, `staff` |

- **`npm run build` in `frontend/` (last 30 lines):**
  ```text
  (!) Some chunks are larger than 500 kB after minification. Consider:
  - Using dynamic import() to code-split the application
  - Use build.rollupOptions.output.manualChunks to improve chunking: https://rollupjs.org/configuration-options/#output-manualchunks
  - Adjust chunk size limit for this warning via build.chunkSizeWarningLimit.

  > smartstock-frontend@1.0.0 build
  > tsc && vite build

  vite v5.4.21 building for production...
  transforming...
  ✓ 2198 modules transformed.
  rendering chunks...
  computing gzip size...
  dist/index.html                   0.52 kB │ gzip:   0.35 kB
  dist/assets/index-DmuFjxqR.css   18.18 kB │ gzip:   4.12 kB
  dist/assets/web-BJR-TQ9j.js       1.25 kB │ gzip:   0.59 kB
  dist/assets/index-83p1JFaZ.js   655.24 kB │ gzip: 185.24 kB
  ✓ built in 5.34s
  ```

- **Mock data usage & imports:**
  - `frontend/src/api/client.ts:18-31` imports `MOCK_*` fixtures from `frontend/src/api/mocks.ts` and uses them only when `memUseMocks === true` (default is `false` at `client.ts:39`).
  - `frontend/src/pages/LoginPage.tsx:9,185`, `frontend/src/context/AuthContext.tsx:15,34,129`, and `frontend/src/components/AppShell.tsx:46,91` reference `mockMode` for the optional "Use frozen-contract mock JSON" toggle in Server & Mode Settings.

- **Mobile / Capacitor & APK:**
  - `mobile/capacitor.config.json` exists (`appId: "app.smartstock.ai"`, `webDir: "../frontend/dist"`, `server.cleartext: true`).
  - Debug APK built: **YES** — `mobile/android/app/build/outputs/apk/debug/app-debug.apk` (`3,977,313` bytes).

---

## 8. SECURITY AND CONFIG

- **`.env` in `.gitignore` & git history:**
  - `.gitignore:10` contains `.env`.
  - `.env` does not exist on disk (`Test-Path .env` -> `False`).
  - `git log --all -- .env` returned empty output (never committed).

- **Hard-coded secrets, passwords, fallback secrets, or connection strings (values masked as `****`):**
  - `backend/config.py:25` — `SECRET_KEY` fallback: `****`
  - `backend/config.py:26` — `JWT_SECRET` fallback: `****`
  - `backend/config.py:29` — `_default_db` SQLite path: `sqlite:///<BASE_DIR>/smartstock.db`
  - `backend/config.py:36-42` — `DEMO_OWNER_EMAIL`, `DEMO_OWNER_PASSWORD`, `DEMO_MANAGER_EMAIL`, `DEMO_MANAGER_PASSWORD`, `DEMO_STAFF1_EMAIL`, `DEMO_STAFF2_EMAIL`, `DEMO_STAFF_PASSWORD` dev fallbacks: `****`
  - `frontend/src/pages/LoginPage.tsx:12-13, 43-51` — Quick Demo Role Fill & initial state email/password: `****`

- **Environment variable names read by code:**
  - `SEED`, `FLASK_ENV`, `PORT`, `SECRET_KEY`, `JWT_SECRET`, `JWT_EXPIRES_HOURS`, `DATABASE_URL`, `DEMO_CITY`, `DEMO_COUNTRY_CODE`, `DEMO_OWNER_EMAIL`, `DEMO_OWNER_PASSWORD`, `DEMO_MANAGER_EMAIL`, `DEMO_MANAGER_PASSWORD`, `DEMO_STAFF1_EMAIL`, `DEMO_STAFF2_EMAIL`, `DEMO_STAFF_PASSWORD`, `GEMINI_API_KEY`, `CORS_ORIGINS`.

- **`DATABASE_URL` handling for SQLite and Postgres:**
  - Yes: `backend/config.py:11-15, 30-32` normalizes `postgres://` → `postgresql://`; `backend/db.py:14-17` applies `check_same_thread=False` only when `url.startswith("sqlite")` and enables `pool_pre_ping=True`; `psycopg2-binary 2.9.12` is installed.

---

## 9. OPEN ISSUES

- **`TODO` / `FIXME` / `HACK` / `not implemented` / `pass`-only functions / `NotImplementedError`:**
  - None found in `backend/`, `frontend/src/`, or `tests/` (AST & regex scan found 0 occurrences).

- **Known bugs or errors observed during audit:**
  1. `backend/routes/orders.py:81-90`: `compute_restaurant_orders` inserts new `OrderSuggestion` rows on every `GET /api/restaurants/{rid}/orders` request without checking/updating existing rows for `(restaurant_id, item_id, for_date)`, causing duplicate rows on repeat page loads.
  2. `backend/routes/predictions.py:150-161`: `weather` (`temp_max: None`, `precipitation: None`, `heavy_rain: False`) and `holiday` (`is_holiday: False`, `days_to_next_holiday: None`) are placeholder defaults until Agent A builds `backend/external/` and `backend/ml/`.
  3. `backend/routes/entries.py:171-287`: `POST /api/restaurants/{rid}/entries` checks `entry_date != today_tz` for Staff only when overwriting an existing entry (`:256-264`), not when Staff creates a brand-new entry for a past date (whereas `PUT /api/entries/{eid}` at `:333` blocks Staff past-day edits).
  4. `Makefile` cannot be executed via `make` on this Windows host because GNU `make` is not installed (`make` command not found), and `make web` uses `cd frontend && ...` which fails in PowerShell 5.1.
  5. `mobile/android/build.gradle` & `mobile/android/gradle/wrapper/gradle-wrapper.properties`: initial Capacitor 6 defaults (Gradle 8.2.1 + AGP 8.2.1) failed under Android Studio's OpenJDK 25 (`Unsupported class file major version 69` / `SelfResolvingDependency`); updated locally to Gradle `9.1.0` and AGP `8.13.0` to build `app-debug.apk`.
  6. Agent B and Agent C work is uncommitted in the working tree (only Phase 1 commit `60bfaed` is committed).

- **Deviations from `PLAN.md`:**
  1. Added `GET /api/geocode`, `PATCH /api/me`, and `GET /api/evaluation/charts/<filename>` to `docs/API_CONTRACT.md` (documented in `docs/ASSUMPTIONS.md` items 3, 4, 7) to support Section 8 UI features (city disambiguation, profile password change, and authenticated chart fetching).
  2. `GET /api/restaurants/{rid}/entries?date=...` returns `items_meta` (without costs) alongside `entries` (`docs/ASSUMPTIONS.md` item 5) so Staff can render the Daily Entry screen while keeping `GET /items` restricted to Owner & Manager per Section 7.
  3. `backend/routes/orders.py` and `backend/routes/predictions.py` implement fallback `ma7`/order logic directly so B4 tests pass prior to Agent A's A3/A4 modules.
  4. `frontend/src/pages/LoginPage.tsx` keeps an optional mock-mode toggle (`mocks.ts` imported in `client.ts`) alongside live API mode (`mockMode` defaults to `false`).

---

## 10. HONEST SUMMARY

- **Overall completion per agent area (based strictly on Accept criteria met):**
  - **Data & ML (Agent A: Phase 1 + A1–A5):** **~8%** (1 of 6 phases partial: Phase 1 models/contract done; A1–A5 are 0% — not started).
  - **Backend (Agent B: B1–B5):** **~80%** (B1, B2, B3 complete [3/3]; B4 partial waiting on A1/A3/A4 [0.5]; B5 partial waiting on live Render cloud deploy & A2 seed [0.5]; 20/20 backend tests pass).
  - **Frontend & Mobile (Agent C: C1–C4):** **~88%** (C1, C3, C4 complete [3/3]; C2 partial [0.5] waiting on A2/A3/A5 data/charts for live `xgb_pooled` and `Evaluation` screens and live Manager/Staff browser E2E).

- **Top 5 blockers to a working demo (ordered by severity):**
  1. **No synthetic demo dataset (`A2` — `backend/seed/demo.py` missing):** Cannot log in as `demo.owner@smartstock.app` / `demo.manager@smartstock.app` / `demo.staff1@smartstock.app` or show 200-day history.
  2. **No ML models (`A3` — `backend/ml/{features,forecast,waste,train}.py` & `models_store/*.joblib` missing):** Predictions never use `xgb_pooled`; only cold-start or `ma7` fallback is available.
  3. **No External Weather & Holiday clients (`A1` — `backend/external/{weather,holidays,geocode}.py` missing):** Predictions show `None`/`False` weather and holiday chips instead of real Open-Meteo and Nager.Date data.
  4. **No Evaluation artifacts (`A5` — `results/tables/*.csv`, `results/charts/*.png`, `RESULTS.md` missing):** Owner Evaluation page (`/evaluation`) has empty tables and no charts.
  5. **No live cloud deployment (`B5` — Render + Postgres `DATABASE_URL` not deployed yet):** Cloud URL acceptance check cannot be verified yet.

- **What CAN be demoed end-to-end right now:**
  - Owner registration (`/register`), Open-Meteo city geocode search & restaurant creation (`/restaurants`), item creation with costs (`/items`), team management (`/people`), daily stock submission (`/entry`) with live consumption calculation and >5% mismatch warnings, Manager approval & mandatory-reason post-approval corrections with audit log (`/approvals`), honest cold-start (`"Not enough data yet"` on `/predictions`), template/Gemini advice card (`/orders`), Owner overview charts & cost summaries (`/overview`), role/restaurant isolation (`20/20` pytest passing), and the compiled Android debug APK (`app-debug.apk`).

- **What CANNOT be demoed right now:**
  - Logging in with the 200-day seeded `Demo Non-Veg Kitchen` accounts, XGBoost (`xgb_pooled`) demand/waste forecasts with real weather & holiday chips, the Evaluation paper tables and 300 dpi charts, or the live Render + Postgres cloud URL.
