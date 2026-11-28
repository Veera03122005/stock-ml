# SmartStock AI — Assumptions Log

Recorded per `PLAN.md` Section 0 Rule 7.

## Phase 1 (Scaffold & Frozen API Contract)
1. **Python & SQLAlchemy compatibility:** Using SQLAlchemy 2.x `DeclarativeBase` with pure `SessionLocal` (instead of Flask-SQLAlchemy-bound models) so both Flask routes (Agent B) and standalone ML/seed scripts (`python -m backend.seed.demo`, `backend.ml.train`, `backend.ml.evaluate`) share the exact same ORM models without requiring a Flask application context.
2. **Database URL normalization:** `backend/config.py` rewrites `postgres://` prefixes to `postgresql://` so Render/Supabase/Neon `DATABASE_URL` values work out of the box with SQLAlchemy 2.x + `psycopg2-binary`.
3. **Profile password change endpoint (`PATCH /api/me`):** Added `PATCH /api/me` to `docs/API_CONTRACT.md` to support Section 8's "Everyone: Profile/password change" screen cleanly.
4. **Geocoding disambiguation (`GET /api/geocode`):** Added `GET /api/geocode` to `docs/API_CONTRACT.md` so the Owner UI city-search picker (Section 4.4 & Section 8) can display candidate locations before calling `POST /api/restaurants`, while `POST /api/restaurants` still supports passing `{name, city}` directly for automated clients.
5. **Staff access to item metadata on Daily Entry:** `GET /api/restaurants/{rid}/items` strictly enforces Section 7 (`Owner, Manager (no cost)`), while `GET /api/restaurants/{rid}/entries?date=...` includes `items_meta` (without `cost_per_unit`) so Staff can render the shared Daily Entry cards and pre-fill yesterday's closing weight.
6. **Makefile on Windows:** GNU `make` is not installed by default on Windows. Added `scripts/setup.ps1`, `scripts/data.ps1`, `scripts/train.ps1`, `scripts/results.ps1`, and `scripts/test.ps1` mirroring the `Makefile` targets.
7. **Evaluation chart serving:** Added `GET /api/evaluation/charts/<filename>` (Owner-only) to serve PNG charts stored in `results/charts/` referenced by `GET /api/evaluation`.
8. **Current calendar vs demo dates:** `PLAN.md` Section 5 fixes the synthetic demo window at `2026-05-01` → `2026-11-16` (200 days). Since today's date (`2026-11-27`) is after `2026-11-16`, archive weather covers those 200 days cleanly.

## Spec Update — Holidays, Weather & Holiday-Type Mapping (A1)
9. **Holiday provider chain:** Holidays are fetched from Calendarific (`CALENDARIFIC_API_KEY`, `country=IN` or restaurant `country_code`), falling back to the Python `holidays` library, and then merged/supplemented with `config/festivals_fallback.yaml` (all YAML rows marked `verified: false`). Results are cached in `external_cache`.
10. **Holiday-type mapping (`non_veg_peak` / `non_veg_dip` / `general`):**
    Each holiday name is deterministically classified into one of three non-veg kitchen demand types (plus `none` on non-holidays):
    - `non_veg_peak` (Section 5 meat peak ×1.4; Bakrid/Eid al-Adha mutton ×1.8): Eid al-Fitr / Ramzan Eid / Id-ul-Fitr, Bakrid / Eid al-Adha / Eid-ul-Zuha, Christmas, New Year's Eve / New Year's Day, Diwali / Deepavali, Dussehra / Vijayadashami, Holi, Pongal / Makar Sankranti, Onam, Baisakhi.
    - `non_veg_dip` (Section 5 meat dip ×0.6): Maha Shivaratri, Janmashtami / Krishna Janmashtami, Ganesh Chaturthi, Good Friday, Buddha Purnima, Mahavir Jayanti, Guru Nanak Jayanti, Ram Navami, Navratri / Shravan fasting days, Gandhi Jayanti (dry/veg observance).
    - `general` (Section 5 general uplift ×1.15): Independence Day, Republic Day, regional bank/public holidays not matching peak/dip keywords.
    - `bakrid_flag`: explicit boolean flag when the holiday name matches Bakrid / Eid al-Adha / Id-ul-Zuha so Mutton receives its ×1.8 multiplier in the synthetic generator.

## Phase A3 — Waste Normalization & Split Boundaries
11. **Waste target normalization:** `wasted` is normalised by each item's trailing 14-day mean consumption (`scale = max(mean_14d_consumption, 1e-3)`), matching the consumption normalization denominator (`PLAN.md` Section 4.1/4.2) so cold-start items with near-zero historical waste never suffer divide-by-zero instability while preserving scale-invariance across items.
12. **Train/Val/Test split:** Fixed 140/20/40 temporal split on `2026-05-01` → `2026-11-16` (`2026-05-01..2026-09-17` train, `2026-09-18..2026-10-07` val, `2026-10-08..2026-11-16` test). Saved models in `models_store/` are fit only on train with early stopping on val (zero test-window leakage).

## Evaluation Follow-up (Order Engine, ₹ Cost Metrics, Tradeoff Sweep & Robustness)
13. **Predicted waste removed from order quantity (`backend/ml/orders.py`):** `need` is computed strictly as `Σ forecast consumption` over `cover_days` (excluding predicted waste). Adding predicted waste to purchase orders creates a positive-feedback loop that inflates over-ordering and worsens spoilage; waste predictions strictly drive kitchen prep-reduction guidance (`"Prep about X less ... tomorrow"`).
14. **Order simulation ₹ cost & stockout definitions (`backend/ml/evaluate.py`):**
    - `stockout_days`: count of item-days in the simulation window where `available < demand`.
    - `short_qty`: total unmet demand units `Σ max(0, demand - available)`.
    - `waste_cost` (₹) = `waste_qty × cost_per_unit`.
    - `stockout_cost` (₹) = `short_qty × (cost_per_unit × 0.60)`, assuming an average 60% lost gross margin relative to ingredient cost per unmet unit.
15. **Cross-item aggregation units:** `forecast_metrics.csv`, `waste_metrics.csv`, and `robustness.csv` avoid mixed-unit (`kg + L + pcs`) MAE/RMSE sums and instead report per-item metrics alongside `MACRO_AVG` (mean of per-item WAPE) and `INR_WEIGHTED` (`Σ cost_per_unit·|y - ŷ| / Σ cost_per_unit·|y|`).
16. **Dish-based margin sensitivity & real cold-start window (`backend/ml/evaluate.py`):**
    - Margin sensitivity sweeps `stockout_cost = short_qty × cost_per_unit × M` for `M ∈ {0.6, 1.0, 1.5, 2.0, 2.5}` (representing dish gross-margin ratios relative to ingredient cost), selecting `z` (both global and per-item) strictly on the 20-day validation window (`2026-09-18..2026-10-07`).
    - Real cold-start (`cold_start.csv`) trains `xgb_pooled` strictly on the `seed=42` demo restaurant and evaluates with zero retraining on the independent `seed=7` (`±20%` factor shift) restaurant using only its first `14`, `30`, or `60` days before walking forward 40 days (`[K, K+39]`), compared against `ma7` and `seasonal_naive` on the exact same days.
17. **Bootstrap 95% confidence intervals (`results/tables/bootstrap_ci.csv`):** Computed with `n_boot = 1000` test-day cluster resamples (`np.random.default_rng(42)`) across all 8 items per sampled calendar day (`xgb_pooled - best_baseline` macro WAPE difference for main test, 14-day cold-start, and robustness; `smartstock_per_item_z - last_week_avg_baseline` total INR cost difference at `0.6x` and `1.5x`).
18. **Live order engine per-item `z` policy & shelf-bucket fallback (`models_store/order_z_policy.json`):** `generate_orders_for_restaurant` loads the validation-selected per-item `z` values computed at the `1.5x` lost-margin multiplier (`Chicken: 0.5, Mutton: 0.5, Fish: 0.0, Eggs: 1.28, Rice: 0.5, Cooking oil: 1.28, Onion: 1.28, Tomato: 1.5`, `z_source="item"`). Unseen/renamed items use the learned shelf-life bucket medians (`shelf_bucket_z`: `<=1d: 0.5`, `2-7d: 1.39`, `>7d: 1.28`, `z_source="shelf_bucket"`) instead of the `0.84/1.28` heuristic.
