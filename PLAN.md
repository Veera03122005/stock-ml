# SmartStock AI — Build Plan v2 (for Antigravity agents)

**Deadline:** tomorrow evening. **Repo:** fresh. **Live weights / IoT:** removed from this app. The ESP32 scale is demoed separately.

**What this build is:** a working multi-restaurant inventory app with three logins (Owner, Manager, Staff). Staff and managers enter daily stock. Managers get ML predictions for consumption and waste and a suggested order list, using weather and holiday APIs and a Gemini explanation. Owners create restaurants, manage people, act as manager or staff when they want, and see every number for any restaurant they own, including costs. It ships as a web app (LAN + cloud URL) and an Android APK.

Put this file in the repo root as `PLAN.md`.

---

## 0. Rules for the agent

1. **Don't fabricate results.** Every number in a table, chart or screen comes from code that ran. If something fails, report it.
2. **Data disclaimer.** The demo restaurant's 200-day history is synthetic. Weather and holidays are real. Say so in the README, on the Evaluation page and in RESULTS.md.
3. **Restaurant isolation is a security rule, not a UI rule.** Every query is filtered by restaurant, and every request is checked against what that user can access. Hiding a menu item doesn't count as access control.
4. **Reproducible.** `SEED=42`, fixed splits, and `make results` rebuilds every table and chart.
5. **Cache API calls** (weather, geocoding, holidays) in the DB or `data/external/`, so the app still works if an API is slow.
6. **Secrets in `.env`** (gitignored). Commit `.env.example`.
7. **Keep moving.** Ask only when truly blocked (e.g. a missing key). Write assumptions to `docs/ASSUMPTIONS.md`.
8. **Plan → build → check → walkthrough** for every phase.

---

## 1. Roles and permissions

| Capability | Owner | Manager | Staff |
|---|---|---|---|
| Sign up on their own | ✅ (`/register`) | ❌ created by Owner | ❌ created by Manager (or Owner) |
| Create / edit restaurants | ✅ own restaurants | ❌ | ❌ |
| Define items (unit, shelf life, delivery gap, cost) | ✅ | ❌ (view only, no cost) | ❌ |
| Create managers | ✅ for own restaurants | ❌ | ❌ |
| Create staff | ✅ | ✅ own restaurant only | ❌ |
| Enter daily stock (opening, delivered, closing, wasted) | ✅ any own restaurant | ✅ assigned restaurant | ✅ assigned restaurant |
| Edit an entry | ✅ | ✅ (after approval, as a correction with a reason) | ✅ own entries, same day, until approved |
| Approve entries | ✅ | ✅ | ❌ |
| ML predictions: consumption, waste, order list, Gemini advice | ✅ | ✅ | ❌ |
| See costs (cost per unit, order value, waste cost, food cost) | ✅ | ❌ | ❌ |
| See all data of a selected restaurant (history, trends, users, audit log) | ✅ | own restaurant, no costs | own entries only |
| Restaurants visible | all they own | exactly one (assigned) | exactly one (assigned) |

**Owner acting as manager or staff:** the Owner has every Manager and Staff capability in each restaurant they own. After login the Owner picks a restaurant from a selector, and every screen (entry, approvals, predictions, orders) works for that restaurant. Entries made by the Owner are stamped `entered_by_role = owner`.

**Isolation tests (must pass):** Owner A cannot read or write anything in Owner B's restaurants. A manager in Restaurant 1 cannot touch Restaurant 2, even under the same owner. Staff cannot call any prediction or approval endpoint. Cost fields never appear in a Manager or Staff response.

---

## 2. Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.11, Flask, Flask-CORS, SQLAlchemy, Alembic (optional), PyJWT, bcrypt |
| Database | SQLite locally. **Postgres on cloud** (Supabase or Neon free tier) through `DATABASE_URL`, because Render's disk is wiped on restart and owner sign-ups would be lost |
| ML | pandas, numpy, scikit-learn, xgboost, matplotlib (paper charts) |
| APIs | Open-Meteo geocoding + forecast + archive (no key), Calendarific holidays (fallback: Python `holidays` package, then `config/festivals_fallback.yaml`), Gemini (`google-genai`, key from AI Studio) |
| Frontend | React 18 + TypeScript + Vite + Tailwind + Recharts + lucide-react, mobile-first |
| Mobile | Capacitor 6 → Android debug APK (Android Studio + SDK on the laptop) |
| Cloud | Render web service (Flask serves the built frontend) + Postgres via `DATABASE_URL` |

---

## 3. Data model

```
users(id, name, email UNIQUE, password_hash, role[owner|manager|staff], created_by, is_active, created_at)
restaurants(id, owner_id→users, name, city, country_code, lat, lon, timezone, created_at)
restaurant_members(user_id→users, restaurant_id→restaurants, role[manager|staff], created_by)  -- one row per manager/staff; exactly one restaurant each
items(id, restaurant_id, name, unit[kg|L|pcs], shelf_life_days, delivery_gap_days, cost_per_unit, is_active)
daily_entries(id, restaurant_id, item_id, entry_date, opening, delivered, closing, wasted,
              consumption  -- computed: opening + delivered − closing − wasted
              status[submitted|approved], entered_by, entered_by_role, approved_by, approved_at,
              created_at, updated_at, UNIQUE(restaurant_id, item_id, entry_date))
entry_corrections(id, entry_id, field, old_value, new_value, reason, corrected_by, corrected_at)
predictions(id, restaurant_id, item_id, target_date, kind[consumption|waste], value, model[xgb_pooled|ma7|none], created_at)
order_suggestions(id, restaurant_id, item_id, for_date, order_qty, cover_days, reason_json, created_at)
external_cache(key, payload_json, fetched_at)        -- weather, geocode, holidays
insights(id, restaurant_id, for_date, text, source[gemini|template], created_at)
audit_log(id, user_id, restaurant_id, action, entity, entity_id, detail_json, at)
```

**Entry rules**
- `consumption = opening + delivered − closing − wasted`. Reject if it's negative. Warn (don't block) if today's opening differs from yesterday's closing by more than 5%.
- Staff can edit their own entry only while `status = submitted` and the date is today in the restaurant's timezone.
- Approving locks the entry. After that, a Manager or Owner correction writes an `entry_corrections` row with a mandatory reason, updates the entry, and logs it in `audit_log`.
- Predictions use **approved** entries. Submitted-but-unapproved entries from today are used with a "pending" flag shown in the UI.

---

## 4. ML design

### 4.1 Consumption forecast (tomorrow, per item)
- **History rule:**
  - fewer than 7 days of approved entries → "Not enough data yet"
  - 7–13 days → 7-day moving average (`ma7`)
  - 14 days or more → **pooled XGBoost**
- **Pooled XGBoost (cold-start friendly):** one global model trained on the demo restaurant's 200 days across all items. The target is **normalised**: consumption ÷ that item's trailing 14-day mean. Features: normalised lags 1 and 7, rolling 7-day normalised mean and std, day of week, weekend, holiday type, days to next holiday, temp max, precipitation, heavy-rain flag, shelf-life bucket. At prediction time, multiply back by the restaurant item's own 14-day mean. That's what lets a new restaurant with 14 days get a real model.
- Baselines for the paper: naive (t−1), seasonal naive (t−7), ma7.

### 4.2 Waste prediction (tomorrow, per item)
- Target: `wasted`, normalised the same way.
- Features: yesterday's waste ratio, 7-day mean waste ratio, closing ÷ consumption (leftover ratio), predicted consumption ÷ opening, shelf life, day of week, holiday, weather.
- Same history rule and pooled-model approach.
- Output: predicted waste qty, plus a suggestion such as "Prep about X less [item] tomorrow". X = predicted waste, capped at 30% of forecast consumption.

### 4.3 Order suggestion (manager screen)
Per item, for the selected date:
```
cover_days   = delivery_gap_days
need         = Σ forecast consumption over cover_days + Σ predicted waste over cover_days
safety       = z × σ_forecast × √cover_days     (z = 0.84 if shelf_life ≤ 2 days, else 1.28)
usable_stock = latest closing, minus any part older than shelf_life (perishables with shelf ≤ 1 day: usable_stock = 0)
order_qty    = max(0, round_up(need + safety − usable_stock, unit step 0.5 kg / 1 L / 1 pc))
```
Each line shows a short reason, e.g. "Covers 2 days · Sunday + festival uplift · 1.2 kg buffer · 0 usable leftover". The Owner also sees `order_qty × cost_per_unit` and a total order value.

### 4.4 APIs feeding the models
- When the Owner creates a restaurant, the city is **geocoded** with the Open-Meteo geocoding API, which stores lat/lon/timezone. If several matches come back, the Owner picks one.
- Weather history (archive API) for training dates, and a 7-day forecast (`forecast_days=7`) for prediction dates (no key).
- Holidays from Calendarific (`CALENDARIFIC_API_KEY` in `.env`, `country=IN` / restaurant `country_code`), falling back to the Python `holidays` package, then `config/festivals_fallback.yaml` with every YAML row marked `verified: false`. Cache everything in `external_cache`.

### 4.5 Gemini advice
- Input: JSON of what the app already computed for that restaurant and date (order list, forecasts, predicted waste, weather and holiday flags, items with rising waste).
- System prompt: *"You advise a restaurant manager. Use only numbers in the JSON. Don't compute or predict anything new. 4 short bullets: what to order, what to prep less, why (weather or holiday), one waste tip."*
- Cached per restaurant per date. If the API fails, a template summary is used. The card is labelled **"AI advice (Gemini) — based on SmartStock's predictions"**. Costs are never sent when a Manager is the viewer.

---

## 5. Demo data (synthetic, 200 days)

`backend/seed/demo.py` creates:
- Owner `demo.owner@smartstock.app`; restaurant **"Demo Non-Veg Kitchen"** (city set in `.env`, default Hyderabad, IN); one manager, two staff (passwords from `.env`)
- 8 items: Chicken (kg, shelf 1, gap 1), Mutton (kg, 1, 1), Fish (kg, 1, 1), Eggs (pcs, 7, 3), Rice (kg, 180, 7), Cooking oil (L, 90, 7), Onion (kg, 14, 3), Tomato (kg, 5, 2), with cost per unit
- 200 days (2026-05-01 → 2026-11-16) of daily entries:
  - **true consumption** = base × day-of-week factor (Sun 1.35, Sat 1.2, Fri 1.05, Mon 0.95, Tue 0.85 for meat, Wed 0.95, Thu 0.9 for meat) × holiday factor (meat peak festivals ×1.4, mutton ×1.8 on Bakrid, meat-dip days ×0.6, general ×1.15) × weather factor (rain > 10 mm ×0.9, temp > 38 °C ×0.95, using **real** archive weather) × trend (+0.05%/day) × lognormal noise (σ 0.10 meat, 0.07 staples)
  - **deliveries** on each item's delivery gap, sized by a simple "last week's average" rule plus noise, so leftovers and waste happen naturally
  - **waste** = perishable leftover past shelf life + 2–6% handling waste + occasional spikes (~3% of days, 10–25%)
  - **closing** = opening + delivered − consumption − waste; next day's opening = closing (with a ±2% count error on 5% of days)
  - human-entry noise: rounding to 0.5 kg / 1 unit, 3% missing days
  - all entries `approved`, plus the last 3 days `submitted` so the approval flow can be demoed
- A second owner, "Test Owner B", with one empty restaurant, for the isolation tests and the cold-start demo ("Not enough data yet")

Write `docs/DATASET.md` with every parameter and a clear synthetic-data statement.

---

## 6. Repo layout

```
smartstock-ai/
├─ PLAN.md README.md Makefile .env.example render.yaml requirements.txt
├─ config/festivals_fallback.yaml
├─ backend/
│  ├─ app.py  config.py  db.py  models.py
│  ├─ auth/        jwt.py  passwords.py  access.py   # require_role, require_restaurant_access, redact_costs
│  ├─ routes/      auth.py  restaurants.py  users.py  items.py  entries.py  predictions.py  orders.py  reports.py  insights.py
│  ├─ external/    geocode.py  weather.py  holidays.py
│  ├─ ml/          features.py  forecast.py  waste.py  orders.py  train.py  evaluate.py  charts.py
│  ├─ llm/         gemini.py
│  └─ seed/        demo.py
├─ models_store/   # trained pooled models (joblib)
├─ results/        tables/  charts/  RESULTS.md
├─ frontend/       # Vite React app
├─ mobile/         # Capacitor Android
├─ docs/           API_CONTRACT.md  ASSUMPTIONS.md  DATASET.md  DEMO.md
└─ tests/          test_access_matrix.py  test_isolation.py  test_entries.py  test_ml_no_leakage.py  test_orders.py
```

---

## 7. API (freeze in `docs/API_CONTRACT.md` in Phase 1)

| Method | Path | Roles | Notes |
|---|---|---|---|
| POST | `/api/auth/register` | public | creates an **Owner** only |
| POST | `/api/auth/login` | public | returns JWT + role + accessible restaurants |
| GET | `/api/me` | all | profile + restaurants |
| GET/POST | `/api/restaurants` | Owner | list own / create (geocodes city) |
| GET/PUT | `/api/restaurants/{rid}` | Owner (Manager read-only, own) | |
| GET/POST | `/api/restaurants/{rid}/items` | GET: Owner, Manager (no cost) · POST/PUT: Owner | |
| GET/POST | `/api/restaurants/{rid}/users` | Owner (managers + staff) · Manager (staff only) | creates member + assignment |
| PATCH | `/api/users/{uid}` | Owner / Manager (own staff) | deactivate, reset password |
| GET | `/api/restaurants/{rid}/entries?date=&from=&to=&item=` | Owner, Manager (all) · Staff (own) | |
| POST | `/api/restaurants/{rid}/entries` | all three | bulk save for one date (all items) |
| PUT | `/api/entries/{eid}` | Staff (own, same day, submitted) · Manager/Owner (correction + reason) | |
| POST | `/api/restaurants/{rid}/entries/approve` | Owner, Manager | `{date}` or `{entry_ids}` |
| GET | `/api/restaurants/{rid}/predictions?date=` | Owner, Manager | consumption + waste per item, model used |
| GET | `/api/restaurants/{rid}/orders?date=` | Owner, Manager | order list; value fields Owner-only |
| GET | `/api/restaurants/{rid}/insights?date=` | Owner, Manager | Gemini/template advice |
| GET | `/api/restaurants/{rid}/reports/summary?from=&to=` | Owner (full) · Manager (no cost) | consumption, waste, trends, food cost (Owner) |
| GET | `/api/restaurants/{rid}/audit?from=&to=` | Owner, Manager | |
| GET | `/api/evaluation` | Owner | paper tables + chart URLs |

All `/{rid}` routes go through `require_restaurant_access(rid)`, then `redact_costs` on the way out.

---

## 8. Screens (mobile-first, 390 px)

**Everyone:** Login · Profile/password change
**Owner:** Register · **Restaurant selector** (top bar) · Restaurants (add/edit, city search with geocode pick) · Items (per restaurant: unit, shelf life, delivery gap, cost) · People (add manager or staff, assign, deactivate) · **Restaurant overview** (all data: entry history table, consumption and waste charts, food cost, waste cost, pending approvals, audit log) · plus every Manager and Staff screen for the selected restaurant · Evaluation (paper results)
**Manager:** Today's entry · Approvals (list of submitted entries, approve all or one, correct with reason) · **Predictions** (per item: tomorrow's consumption, predicted waste, model badge `XGBoost / 7-day avg / Not enough data`, weather + holiday chips) · **Order list** (qty, cover days, reason; Gemini advice card) · Staff (add/deactivate) · History (no costs)
**Staff:** Today's entry · My entries (edit while allowed)

**Daily entry screen (shared):** date (default today), one card per item with opening (pre-filled from yesterday's closing, editable), delivered, closing weight, wasted, and a live consumption preview. Opening/closing mismatch and negative-consumption warnings show inline. A single **Save** posts the whole day. A status chip per item shows submitted or approved.

---

## 9. Phases and agents

Three agents in Antigravity's Agent Manager, each owning its own folders:

| Agent | Owns | Phases |
|---|---|---|
| **A — Data & ML** | `backend/ml backend/external backend/seed config/ models_store/ results/ tests/test_ml_*` | 1 (contract) → A1 → A2 → A3 → A4 → A5 |
| **B — Backend app** | `backend/app.py config.py db.py models.py auth/ routes/ llm/ tests/ (rest) render.yaml` | B1 → B2 → B3 → B4 → B5 |
| **C — Frontend & mobile** | `frontend/ mobile/ docs/DEMO.md README.md` | C1 → C2 → C3 → C4 |

### Phase 1 (Agent A, ~45 min) — scaffold + contract
Repo layout, Makefile (`setup data train results api web test`) and Windows PowerShell scripts in `scripts/` (`setup.ps1`, `data.ps1`, `train.ps1`, `results.ps1`, `test.ps1`), `.env.example`, SQLAlchemy models from Section 3, `/api/health`. **Freeze `docs/API_CONTRACT.md`** with request/response examples for every route in Section 7.
**Accept:** `make setup` works; tables get created; contract committed. Agents B and C start.

### Agent A — Data & ML
- **A1 (~45 min) External APIs:** geocode, weather archive + forecast, holidays with cache and fallback. *Accept:* a weather value for each of the 200 demo dates; geocoding "Hyderabad" returns lat/lon/timezone.
- **A2 (~1.5 h) Demo seed:** Section 5 generator writes straight into the DB, plus Owner B. *Accept:* 8 items × 200 days; consumption identity holds for every row; missing-day and spike rates within ±1 point of config.
- **A3 (~2 h) Models:** features, pooled XGBoost for consumption and waste, history rule, ma7 fallback. Time split on the demo data: 140 train / 20 val / 40 test, walk-forward one day ahead. Saved with joblib. *Accept:* the no-leakage test passes; `predict(restaurant, date)` returns a value and model badge for every item.
- **A4 (~45 min) Order engine:** Section 4.3, plus unit tests on 3 hand-calculated cases. *Accept:* test values match.
- **A5 (~1.5 h) Paper results:** `make results` writes
  - `forecast_metrics` (MAE, RMSE, WAPE per item: naive, seasonal naive, ma7, pooled XGB)
  - `waste_metrics` (MAE, WAPE vs naive "same as yesterday" and 7-day mean)
  - `cold_start` (pooled XGB error when a restaurant has only 14 / 30 / 60 days of history, simulated by truncating the demo data, vs ma7)
  - `order_simulation` (over the test window: waste qty, stockout days, fill rate for the SmartStock order rule vs "order last week's average")
  - charts at 300 dpi: actual vs predicted (Chicken), WAPE by model, cold-start curve, waste predicted vs actual, waste vs stockouts by policy, feature importance
  - `RESULTS.md`: one honest paragraph per table plus the synthetic-data statement
  *Accept:* `make clean data train results` twice gives identical numbers.

### Agent B — Backend app
- **B1 (~1.5 h) Auth + access:** register (Owner), login, JWT, bcrypt, `require_role`, `require_restaurant_access`, `redact_costs` serializer. *Accept:* `test_access_matrix.py` (every role × every route → 200/403) and `test_isolation.py` (Owner A vs B, Restaurant 1 vs 2) pass.
- **B2 (~1.5 h) Restaurants, items, users:** CRUD per contract, with geocode on create (calls A1). Owner creates managers; Manager creates staff for their restaurant only. *Accept:* a manager trying to create a manager or another restaurant's staff gets 403.
- **B3 (~1.5 h) Daily entries + approvals:** bulk save, same-day staff edit, approve, correction with reason, audit log, entry rules from Section 3. *Accept:* tests cover negative consumption rejected, staff editing after approval → 403, staff editing yesterday → 403, correction writes an audit row.
- **B4 (~1 h) Predictions, orders, reports:** wire A3/A4 into the routes. Reports compute consumption, waste, food cost and waste cost (cost only for the Owner). *Accept:* Manager response contains no cost keys (test); the new restaurant shows "Not enough data yet".
- **B5 (~1 h) Gemini + cloud:** `llm/gemini.py` per Section 4.5 with template fallback; `render.yaml`; `DATABASE_URL` Postgres; the seed runs once if the DB is empty. *Accept:* the cloud URL logs in as the demo owner and shows predictions.

### Agent C — Frontend & mobile
- **C1 (~2 h)** Login, Register, restaurant selector, role-aware menu and routing, against mock JSON from the contract.
- **C2 (~2.5 h)** Daily entry, approvals, predictions, order list + Gemini card, restaurant overview with charts, items, people, history, evaluation page. Switch to the live API as B's routes come up.
- **C3 (~1 h)** Capacitor APK: API base URL setting on the login screen (default LAN IP, saved in Preferences), cleartext allowed for LAN, debug APK built.
- **C4 (~45 min)** README (5-command setup, Gemini key, LAN IP, cloud URL, disclaimer, Mermaid architecture) and `docs/DEMO.md` (4-minute script below).

---

## 10. Timeline

| When | A | B | C |
|---|---|---|---|
| Tonight (~5 h) | 1, A1, A2 | B1, B2 | C1 |
| Tomorrow morning (~5 h) | A3, A4 | B3, B4 | C2 |
| Tomorrow afternoon (~4 h) | A5 → paper results | B5 → cloud live | C3 APK, C4 docs |
| Last hour | Full run-through in all three roles on phone (LAN), APK and cloud URL. Final `make results`. |

**Your checkpoints:** before you sleep (login + isolation tests green, demo data seeded), late morning (entry → approve → predictions working end to end), 2 hours before the deadline (APK + cloud + results).

**If something runs late, simplify it but keep it:**
- XGBoost tuning → defaults (depth 4, 300 trees, lr 0.05)
- Restaurant overview charts → two charts (consumption, waste) instead of four
- Gemini → template advice only (still labelled)
- Cloud → deploy with SQLite and note that data resets on restart (only if Postgres setup blocks)

**Never compromised:** isolation and access tests, cost redaction, the entry/approval rules, honest results, the synthetic-data disclaimer.

---

## 11. Demo script (4 minutes)

1. **Register** a new owner → create "My Biryani House" (city search picks the location) → add 3 items → create a manager. The Predictions screen says "Not enough data yet", which is the honest cold-start.
2. Log in as the **demo owner** → select Demo Non-Veg Kitchen → overview with 200 days of consumption and waste, food cost, waste cost.
3. Log in as **staff** on the phone (APK) → fill today's opening, delivered, closing weight and wasted → Save. Try editing yesterday's entry → blocked.
4. Log in as **manager** → approve today's entries → Predictions (tomorrow's consumption + predicted waste, XGBoost badge, rain/holiday chips) → **Order list** with reasons → Gemini advice. Point out that no costs are visible.
5. Back as the **owner** → the same order list now shows order value → Evaluation page with the paper tables.
6. Show that the **manager can't open another restaurant** (403).

---

## 12. Kickoff prompts

**Agent A (start first):**
> Read PLAN.md fully. It's the only spec. You are Agent A (Data & ML). Follow the Section 0 rules. Do Phase 1 and freeze docs/API_CONTRACT.md, then tell me it's frozen. Then do A1–A5 in order, editing only the folders you own. For each phase: write an implementation plan, build it, run its Accept checks and show the output, then continue unless a check fails or you need a key. Never invent result numbers.

**Agent B (after the contract is frozen):**
> Read PLAN.md fully. It's the only spec. You are Agent B (Backend app). Implement docs/API_CONTRACT.md exactly. Do B1–B5 in order, editing only the folders you own. B1's access-matrix and isolation tests must pass before B2 starts. Use tests/fixtures until Agent A's seed and models exist.

**Agent C (after the contract is frozen):**
> Read PLAN.md fully. It's the only spec. You are Agent C (Frontend & mobile). Build every screen in Section 8 against mock JSON from docs/API_CONTRACT.md, mobile-first at 390 px, then switch to the live API as routes come up. Then C3 (APK) and C4 (README, DEMO.md). Edit only frontend/, mobile/, README.md and docs/DEMO.md.
