# SmartStock AI — Plan Addendum v3 (5 new features)

This extends `PLAN.md`; where they conflict, this file wins. Every rule in `PLAN.md` Section 0 still applies.

## Hard rules for this addendum

- Don't touch `results/` (tag `results-v1`). These features add no new paper results.
- Every new route uses `require_role` + `require_restaurant_access` + `redact_costs`, like the existing ones.
- Every new test runs offline. Mock Gemini and any network call.
- Add new routes to `docs/API_CONTRACT.md` before building them (Step 0).
- Commit and push after each feature. Show `pytest -v` output each time.

## Build order

| Step | Feature | Backend | Frontend | Approx. |
| --- | --- | --- | --- | --- |
| 0 | Contract addendum (all new routes and tables) | ✔ | — | 30 min |
| 1 | F1-A Sheet import (CSV/XLSX) | ✔ | ✔ | 1.5 h |
| 2 | F2 Today's prep plan | ✔ | ✔ | 1 h |
| 3 | F3 Alerts | ✔ | ✔ | 1 h |
| 4 | F4 Supplier order message | ✔ | ✔ | 1 h |
| 5 | F5 Weekly owner report (PDF) | ✔ | ✔ | 1.5 h |
| 6 | F1-B Photo/PDF import via Gemini | ✔ | ✔ | 1.5 h |

Backend and frontend can run in parallel per feature once Step 0 is done. If time runs short, F1-B is the one to leave until last.

---

## Step 0 — Contract and schema

New tables:

- `imports(id, restaurant_id, uploaded_by, filename, file_sha256, file_type[csv|xlsx|pdf|image], status[preview|committed|failed], rows_json, created_at, committed_at, UNIQUE(restaurant_id, file_sha256))`
- `suppliers(id, restaurant_id, name, phone, whatsapp_phone, notes, is_active)`
- `items.supplier_id → suppliers.id` (nullable)
- `purchase_orders(id, restaurant_id, supplier_id, for_date, lines_json, channel[whatsapp|sms|copy], sent_by, sent_at)`
- `alert_dismissals(id, user_id, restaurant_id, alert_key, dismissed_for_date)`

New routes go into `docs/API_CONTRACT.md` with request/response examples.
Add `openpyxl`, `rapidfuzz`, `pdfplumber`, `reportlab`, `Pillow` to `requirements.txt`.

---

## F1 — Upload sheets and documents

### F1-A: CSV / Excel (do first)

**Who:** Owner, Manager, Staff (own restaurant only).

**Flow:** UPLOAD → PREVIEW (nothing saved) → user corrects → COMMIT → entries saved as `submitted` → normal manager approval.

- `GET /api/restaurants/{rid}/imports/template` returns an `.xlsx` pre-filled with this restaurant's item names and units, with columns `date, item, opening, delivered, closing, wasted`.
- `POST /api/restaurants/{rid}/imports` takes a multipart file (`.csv`/`.xlsx`, ≤ 5 MB). The same file uploaded twice for a restaurant returns `409`.
- Column names are matched flexibly (`"Opening Stock"`, `"open"`, `"closing wt"` all work).
- Item names are fuzzy-matched to the restaurant's items (`rapidfuzz >= 85`). Unmatched rows are flagged, never dropped.
- The response is a preview: per row, the parsed values, matched item, computed consumption, and errors/warnings (negative consumption, unknown item, missing value, opening ≠ yesterday's closing by more than 5%, date not allowed for this role, entry already approved).
- `POST /api/restaurants/{rid}/imports/{import_id}/commit` takes the corrected rows and saves them through the same validation as the normal entry route (staff: today only; approved entries can't be overwritten; one entry per restaurant + item + date). Writes `audit_log` with action `import`.

**Frontend:** an `"Upload sheet"` button on Daily Entry and a new Import page. It has a file picker, a `"Download template"` link, a preview table with errors in red and editable cells, an item dropdown for unmatched rows, and a Commit button. A summary follows (`"12 rows saved as submitted, 2 skipped"`).

**Tests:** CSV and XLSX happy paths; `"chiken"` matches Chicken; unknown item flagged; staff uploading a past date gets row errors and nothing saved for those rows; duplicate file → `409`; committed rows are `submitted`, not `approved`; a manager importing into another restaurant → `403`.

### F1-B: Photos and PDFs (do last)

- Accept `.pdf`, `.jpg`, `.jpeg`, `.png` (≤ 10 MB) on the same upload route.
- PDF: try `pdfplumber` tables first. If there are none, render the pages to images.
- Images: validate with `Pillow` (type, size, min 600 px, fix EXIF rotation), then send to Gemini (`GEMINI_MODEL`) with a strict JSON schema prompt `{"rows":[{"date","item","opening","delivered","closing","wasted"}]}`. Validate the reply, retry once, and if it still fails show `"Could not read this document, please enter manually"`.
- Extracted rows go into the same preview → correct → commit flow, each with a `"Read by AI, please check"` badge. Nothing is ever committed automatically. No cost data is sent to Gemini.

**Tests** use mocked Gemini replies: valid JSON; invalid then valid on retry; total failure.

---

## F2 — Today's prep plan

**Who:** Owner and Manager (quantities only for Manager, like everything else).

`GET /api/restaurants/{rid}/prep-plan?date=` (default: today in the restaurant's timezone). Per item:

```text
forecast_today   = consumption forecast for that date (backend/ml, same model as predictions)
waste_adjust     = min(predicted waste, 30% of forecast_today)
prep_qty         = max(0, round_to_unit(forecast_today − waste_adjust))
usable_stock     = yesterday's approved/submitted closing (0 for shelf <= 1 day) + deliveries already entered today
shortfall        = max(0, prep_qty − usable_stock)
```

Returns `prep_qty`, `usable_stock`, `shortfall`, a one-line reason (`"Saturday + festival, prep 10% less than usual waste suggests"`), the model badge and weather/holiday context. Items under the `"not enough data"` rule show a message instead of a number.

**Frontend:** a Today's Prep card at the top of the Manager and Owner home screens. It lists items with prep quantities, and any shortfall shows in red with `"Order or move stock now"`. It's printable (a simple print-styled view) so it can be pinned in the kitchen.

**Tests:** prep never negative; the waste cap applies; perishable leftover is ignored; Staff → `403`; the new restaurant shows `"Not enough data yet"`.

---

## F3 — Alerts

**Who:** Owner and Manager. Computed when requested (no background jobs), and cached per restaurant per day.

`GET /api/restaurants/{rid}/alerts?date=` returns a list of `{key, type, severity[high|medium|low], item_id?, title, detail, action_hint}`.

| Type | Rule | Severity |
| --- | --- | --- |
| `stockout_risk` | usable stock today < 60% of today's forecast | `high` |
| `shortfall_after_delivery` | next delivery is > 1 day away and stock + delivery < forecast over that gap | `high` |
| `waste_trend` | waste ratio for the last 7 days is >= 30% higher than the 7 days before (at least 7 days of data) | `medium` |
| `missing_entry` | no entry for yesterday for any active item | `medium` |
| `pending_approvals` | submitted entries older than 1 day | `medium` |
| `opening_mismatch` | today's opening differs from yesterday's closing by > 5% | `low` |
| `forecast_drift` | over the last 7 days, the forecast-vs-actual WAPE for this restaurant is > 15% | `low` (`"predictions less reliable this week"`) |

The Owner also sees a `cost_impact` (₹) on waste and stockout alerts. `redact_costs` strips it for Manager.
`POST /api/restaurants/{rid}/alerts/{key}/dismiss` hides the alert for that user for that day.

**Frontend:** a bell icon with a count in the top bar, an Alerts page sorted by severity, and each alert linking to the right screen (Approvals, Daily Entry, Orders).

**Tests:** each rule triggers on a fixture built for it and stays quiet on clean data; dismiss hides it for that user only; Manager sees no `cost_impact`; Staff → `403`.

---

## F4 — Supplier order message

**Who:** Owner manages suppliers. Owner and Manager send orders.

- `GET/POST/PUT /api/restaurants/{rid}/suppliers` (Owner writes; Manager reads name and phone). Items get an optional supplier (Items screen dropdown).
- `GET /api/restaurants/{rid}/orders/messages?date=` groups the order list by supplier and returns a ready-to-send message per supplier:

```text
Hi <Supplier>, order from <Restaurant> for <date>:
• Chicken – 24.5 kg
• Mutton – 8 kg
Please confirm. – <Manager name>
```

The message contains no prices. Items without a supplier are grouped under `"No supplier set"`.

- The manager can edit quantities before sending. `POST /api/restaurants/{rid}/purchase-orders` records the final quantities, supplier, channel and who sent it, and writes `audit_log`. These records are useful later as real ordering data.

**Frontend:** on the Orders screen, a `"Send to suppliers"` button opens one card per supplier with editable quantities and three buttons: WhatsApp (opens `https://wa.me/<phone>?text=<encoded message>`), SMS (`sms:<phone>?body=...`) and Copy. Tapping any of them records the purchase order. An Order history list follows.

**Tests:** grouping by supplier; no price anywhere in the message, even for the Owner; edited quantities are what gets saved; Manager can't create suppliers (`403`); Staff → `403`.

---

## F5 — Weekly owner report

**Who:** Owner only.

`GET /api/restaurants/{rid}/reports/weekly?week_start=YYYY-MM-DD` returns JSON, and `...&format=pdf` returns a downloadable PDF built with `reportlab`.

Contents, for the week vs the previous week:
- Consumption per item (qty, % change)
- Waste per item (qty and ₹), plus the top 3 wasted items
- Food cost (₹) and waste cost as a % of food cost
- Stockout signals (days a closing of 0 was recorded for an item)
- Forecast accuracy for the week: WAPE per item, computed by re-running the forecast for each day using only data available up to the day before. Label it exactly that way.
- Data discipline: missing entry days, late approvals, corrections made
- Orders sent (count per supplier)

Email is optional: if `SMTP_HOST`/`SMTP_USER`/`SMTP_PASSWORD`/`REPORT_FROM` are set, show `"Email to me"`. Otherwise only download and share. Don't fail if SMTP isn't configured.

**Frontend:** a Weekly report page on Owner's Overview, with a week picker, the on-screen summary and charts, and a Download PDF button.

**Tests:** the numbers match a hand-built fixture week; accuracy uses no future data (corrupt future rows and the result doesn't change); Manager → `403`; the PDF opens and is non-empty.

---

## Done when

- [ ] All new tests pass offline; total test count rises; `results/` unchanged vs `results-v1`
- [ ] Each feature works on phone width for the right roles, with screenshots
- [ ] The demo script (`PLAN.md` Section 11) gains: upload a sheet → approve; today's prep card; alert bell; send a WhatsApp order; download the weekly PDF
- [ ] Pushed to `origin/master`; Render redeployed; APK rebuilt
