# SmartStock AI — 4-Minute Live Demo Script

**Synthetic Data Statement:** During this demo, *Demo Non-Veg Kitchen* uses a synthetic 200-day dataset (`2026-05-01` → `2026-11-16`, `SEED=42`) paired with real Open-Meteo archive weather and Nager.Date holidays.

---

## Pre-Demo Checklist
1. Flask API running on `0.0.0.0:5000` (with demo seed and trained models loaded).
2. Laptop LAN IP configured in the Android APK's **Server & Mode Settings** on the Login screen (`http://<LAN_IP>:5000`).
3. Web browser open at `http://localhost:5173` (or cloud URL) at 390 px mobile layout.

---

## Step 1 (0:00 – 0:45) — Register New Owner & Honest Cold-Start
1. On **Login**, tap **Create Owner Account** (`/register`).
2. Register a new Owner (e.g., `Aarav Sharma`).
3. On **Restaurants**, enter `My Biryani House`, search city `Hyderabad`, click **Find**, select the Indian geocode match (`Asia/Kolkata`), and tap **Create Restaurant**.
4. Open **Items** and add 3 items (e.g., Chicken, Mutton, Rice).
5. Open **People** and create a Manager for *My Biryani House*.
6. Open **Predictions**: highlight the **"Not enough data yet"** badge — honest cold-start behavior when fewer than 7 approved days exist.

## Step 2 (0:45 – 1:25) — Demo Owner Overview & Costs
1. Sign out and log in as the **Demo Owner** (`demo.owner@smartstock.app`).
2. Use the top-bar **Restaurant selector** to pick **Demo Non-Veg Kitchen**.
3. Show **Overview** (`/overview`): 200-day consumption & waste charts, **Food Cost (₹)**, **Waste Cost (₹)**, pending approvals count, and the audit log.

## Step 3 (1:25 – 2:10) — Staff Daily Entry on Android APK
1. Open the **Android APK** on the phone and log in as **Demo Staff 1** (`demo.staff1@smartstock.app`).
2. Notice Staff only sees **Today's Entry**, **My Entries**, and **Profile** (no predictions, no approvals, no costs).
3. On **Today's Entry**, verify yesterday's closing is pre-filled as today's opening, enter `delivered`, `closing`, and `wasted`, point out the live consumption calculation and >5% mismatch warning, and tap **Save Day**.
4. Open **My Entries** and try editing yesterday's entry → show that editing past days (and approved entries) is blocked (`403` / locked).

## Step 4 (2:10 – 3:05) — Manager Approval, Predictions, Orders & Gemini Advice
1. Log in as **Demo Manager** (`demo.manager@smartstock.app`).
2. Open **Approvals** and tap **Approve All** for today's submitted entries.
3. Open **Predictions**: show tomorrow's consumption forecast, predicted waste, `"Prep about X less ... tomorrow"`, `XGBoost` model badges, and real weather/holiday chips.
4. Open **Order List**: show suggested order quantities, cover days, buffer reasons, and the **AI advice (Gemini) — based on SmartStock's predictions** card. Emphasize that **no cost or rupee values** appear anywhere on Manager screens.

## Step 5 (3:05 – 3:40) — Owner Order Value & Evaluation Results
1. Switch back to the **Demo Owner** on **Order List**: the exact same order list now displays `cost_per_unit`, line `order_value`, and `total_order_value`.
2. Open **Evaluation**: show the synthetic-data disclaimer, `forecast_metrics`, `waste_metrics`, `cold_start` (14 / 30 / 60 days), `order_simulation` tables, and 300 dpi charts.

## Step 6 (3:40 – 4:00) — Multi-Tenant Isolation Check
1. Demonstrate that a Manager assigned to Restaurant 1 receives `403 Forbidden` if attempting to access Restaurant 2 or Owner-only routes (enforced server-side via `require_restaurant_access` and `require_role`, verified by `tests/test_isolation.py` and `tests/test_access_matrix.py`).

---

## Addendum v3 Walkthrough (5 New Operational Features)
1. **Upload Sheet / Photo (`/imports` from Daily Entry):** Tap **Upload sheet**, download the pre-filled `.xlsx` template, upload a `.csv`/`.xlsx` (or photo/PDF ledger; rows parsed by AI show `"Read by AI, please check"`), verify fuzzy item matches & edit any cells, then click **Commit Import as Submitted** and approve on **Approvals**.
2. **Today's Prep Plan (`/overview` and `/predictions`):** View the **Today's Prep Plan** card at the top showing `prep_qty`, `usable_stock`, `shortfall` ("Order or move stock now"), and tap **Print** for a kitchen sheet.
3. **Operational Alerts (Bell icon → `/alerts`):** Check the top-bar notification bell badge count, open **Alerts** sorted `high -> medium -> low`, jump to `/orders` or `/approvals`, or tap **×** to dismiss an alert for today.
4. **Supplier Order Messages (`/items` + `/orders`):** Add a supplier on **Items** and link an ingredient, then open **Order List**, tap **Send to suppliers**, edit quantities, and send a price-free **WhatsApp**, **SMS**, or **Copy** message (recording the purchase order + history).
5. **Weekly Owner Report (`/overview` → **Weekly PDF** or `/reports/weekly`):** Pick a week, review food vs waste cost, top 3 wasted items, walk-forward causal WAPE accuracy, and tap **Download PDF**.
