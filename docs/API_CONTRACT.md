# SmartStock AI — Frozen API Contract (v1)

**Status:** FROZEN (Phase 1)  
**Base URL:** `/api` (e.g. `http://localhost:5000/api`)  
**Content-Type:** `application/json`

---

## Global Conventions

### Authentication & Headers
- All authenticated endpoints require:
  ```
  Authorization: Bearer <jwt_token>
  ```
- JWT payload contains at minimum: `sub` (user id as string or int), `role` (`owner` | `manager` | `staff`), `exp`, `iat`.
- Deactivated users (`is_active == false`) receive `403` on login and on any authenticated request.

### Isolation & Security Rules
- Every `/restaurants/{rid}/...` route passes through `require_restaurant_access(rid)`:
  - `owner`: allowed iff `restaurant.owner_id == current_user.id`
  - `manager` / `staff`: allowed iff `restaurant_members` maps `current_user.id` to `rid`
  - Otherwise returns `403 Forbidden` (or `404` if restaurant does not exist; never reveal another owner's restaurant data).
- Every response passes through `redact_costs(payload, user.role)`:
  - Cost fields (`cost_per_unit`, `order_value`, `total_order_value`, `food_cost`, `waste_cost`, `total_cost`) are **completely omitted** (not `null`, not `0`) when `role` is `manager` or `staff`.

### Standard Error Envelope
All non-2xx responses return JSON:
```json
{
  "error": {
    "code": "FORBIDDEN",
    "message": "You do not have access to this restaurant.",
    "details": {}
  }
}
```
Common HTTP statuses: `400` validation error, `401` missing/invalid JWT or bad credentials, `403` forbidden role/restaurant/edit window, `404` resource not found, `409` duplicate conflict (e.g. email exists or entry already approved), `503` degraded dependency.

---

## 0. Health Check

### `GET /api/health`
- **Roles:** public
- **Response `200 OK`:**
```json
{
  "status": "ok",
  "db": "ok"
}
```

---

## 1. Auth & Profile

### `POST /api/auth/register`
Creates an **Owner** account only.
- **Roles:** public
- **Request:**
```json
{
  "name": "Aarav Sharma",
  "email": "aarav@biryanihouse.in",
  "password": "StrongPassword123!"
}
```
- **Response `201 Created`:**
```json
{
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "user": {
    "id": 3,
    "name": "Aarav Sharma",
    "email": "aarav@biryanihouse.in",
    "role": "owner",
    "is_active": true
  },
  "restaurants": []
}
```
- **Errors:** `400` invalid email/password, `409` email already registered.

### `POST /api/auth/login`
- **Roles:** public
- **Request:**
```json
{
  "email": "demo.owner@smartstock.app",
  "password": "DemoOwner123!"
}
```
- **Response `200 OK`:**
```json
{
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "user": {
    "id": 1,
    "name": "Demo Owner",
    "email": "demo.owner@smartstock.app",
    "role": "owner",
    "is_active": true
  },
  "restaurants": [
    {
      "id": 1,
      "owner_id": 1,
      "name": "Demo Non-Veg Kitchen",
      "city": "Hyderabad",
      "country_code": "IN",
      "lat": 17.38405,
      "lon": 78.45636,
      "timezone": "Asia/Kolkata"
    }
  ]
}
```
- **Errors:** `401` invalid credentials, `403` account deactivated.

### `GET /api/me`
- **Roles:** `owner`, `manager`, `staff`
- **Response `200 OK`:**
```json
{
  "user": {
    "id": 2,
    "name": "Demo Manager",
    "email": "demo.manager@smartstock.app",
    "role": "manager",
    "is_active": true
  },
  "restaurants": [
    {
      "id": 1,
      "owner_id": 1,
      "name": "Demo Non-Veg Kitchen",
      "city": "Hyderabad",
      "country_code": "IN",
      "lat": 17.38405,
      "lon": 78.45636,
      "timezone": "Asia/Kolkata"
    }
  ]
}
```

### `PATCH /api/me`
Supports profile name / password change for the authenticated user (Section 8).
- **Roles:** `owner`, `manager`, `staff`
- **Request:**
```json
{
  "name": "Demo Manager Updated",
  "current_password": "DemoManager123!",
  "new_password": "NewManagerPassword123!"
}
```
- **Response `200 OK`:**
```json
{
  "user": {
    "id": 2,
    "name": "Demo Manager Updated",
    "email": "demo.manager@smartstock.app",
    "role": "manager",
    "is_active": true
  }
}
```
- **Errors:** `400` if `new_password` provided without valid `current_password`.

---

## 2. Restaurants & Geocoding

### `GET /api/geocode?city=Hyderabad&country_code=IN`
Helper for the Owner city-search UI (Section 4.4 & Section 8) using Open-Meteo geocoding.
- **Roles:** `owner`
- **Response `200 OK`:**
```json
{
  "results": [
    {
      "name": "Hyderabad",
      "country_code": "IN",
      "admin1": "Telangana",
      "lat": 17.38405,
      "lon": 78.45636,
      "timezone": "Asia/Kolkata"
    },
    {
      "name": "Hyderabad",
      "country_code": "PK",
      "admin1": "Sindh",
      "lat": 25.39242,
      "lon": 68.37366,
      "timezone": "Asia/Karachi"
    }
  ]
}
```

### `GET /api/restaurants`
- **Roles:** `owner` (403 for `manager`, `staff` — they use `/api/me` or `/api/restaurants/{rid}`)
- **Response `200 OK`:**
```json
{
  "restaurants": [
    {
      "id": 1,
      "owner_id": 1,
      "name": "Demo Non-Veg Kitchen",
      "city": "Hyderabad",
      "country_code": "IN",
      "lat": 17.38405,
      "lon": 78.45636,
      "timezone": "Asia/Kolkata",
      "created_at": "2026-11-27T14:00:00Z"
    }
  ]
}
```

### `POST /api/restaurants`
Creates a restaurant owned by the authenticated Owner. If `lat`, `lon`, `timezone`, `country_code` are provided (from geocode pick), uses them directly; otherwise calls Open-Meteo geocoding for `city`.
- **Roles:** `owner`
- **Request:**
```json
{
  "name": "My Biryani House",
  "city": "Hyderabad",
  "country_code": "IN",
  "lat": 17.38405,
  "lon": 78.45636,
  "timezone": "Asia/Kolkata"
}
```
(Minimal request `{ "name": "My Biryani House", "city": "Hyderabad" }` auto-geocodes and selects the top match; if `disambiguate: true` and multiple matches exist, returns `409` with `error.details.candidates`.)
- **Response `201 Created`:**
```json
{
  "restaurant": {
    "id": 2,
    "owner_id": 1,
    "name": "My Biryani House",
    "city": "Hyderabad",
    "country_code": "IN",
    "lat": 17.38405,
    "lon": 78.45636,
    "timezone": "Asia/Kolkata",
    "created_at": "2026-11-27T15:00:00Z"
  }
}
```

### `GET /api/restaurants/{rid}`
- **Roles:** `owner` (own), `manager` (own, read-only)
- **Response `200 OK`:**
```json
{
  "restaurant": {
    "id": 1,
    "owner_id": 1,
    "name": "Demo Non-Veg Kitchen",
    "city": "Hyderabad",
    "country_code": "IN",
    "lat": 17.38405,
    "lon": 78.45636,
    "timezone": "Asia/Kolkata",
    "created_at": "2026-11-27T14:00:00Z"
  }
}
```

### `PUT /api/restaurants/{rid}`
- **Roles:** `owner` (own)
- **Request:**
```json
{
  "name": "Demo Non-Veg Kitchen Central",
  "city": "Hyderabad",
  "country_code": "IN",
  "lat": 17.38405,
  "lon": 78.45636,
  "timezone": "Asia/Kolkata"
}
```
- **Response `200 OK`:** same envelope as `GET /api/restaurants/{rid}`.

---

## 3. Items

### `GET /api/restaurants/{rid}/items`
- **Roles:** `owner` (includes `cost_per_unit`), `manager` (omits `cost_per_unit`)
- **Query params:** `include_inactive=true|false` (default `false`)
- **Response `200 OK` (Owner):**
```json
{
  "items": [
    {
      "id": 1,
      "restaurant_id": 1,
      "name": "Chicken",
      "unit": "kg",
      "shelf_life_days": 1,
      "delivery_gap_days": 1,
      "cost_per_unit": 240.0,
      "is_active": true
    }
  ]
}
```
- **Response `200 OK` (Manager — cost redacted):**
```json
{
  "items": [
    {
      "id": 1,
      "restaurant_id": 1,
      "name": "Chicken",
      "unit": "kg",
      "shelf_life_days": 1,
      "delivery_gap_days": 1,
      "is_active": true
    }
  ]
}
```

### `POST /api/restaurants/{rid}/items`
- **Roles:** `owner` (own)
- **Request:**
```json
{
  "name": "Chicken",
  "unit": "kg",
  "shelf_life_days": 1,
  "delivery_gap_days": 1,
  "cost_per_unit": 240.0
}
```
- **Response `201 Created`:**
```json
{
  "item": {
    "id": 1,
    "restaurant_id": 1,
    "name": "Chicken",
    "unit": "kg",
    "shelf_life_days": 1,
    "delivery_gap_days": 1,
    "cost_per_unit": 240.0,
    "is_active": true
  }
}
```

### `PUT /api/restaurants/{rid}/items/{item_id}`
- **Roles:** `owner` (own)
- **Request:** partial or full item fields (`name`, `unit`, `shelf_life_days`, `delivery_gap_days`, `cost_per_unit`, `is_active`).
- **Response `200 OK`:** `{"item": { ... }}`.

---

## 4. Users & Restaurant Members

### `GET /api/restaurants/{rid}/users`
- **Roles:** `owner` (returns managers + staff of `{rid}`), `manager` (returns staff of `{rid}` only)
- **Response `200 OK`:**
```json
{
  "users": [
    {
      "id": 2,
      "name": "Demo Manager",
      "email": "demo.manager@smartstock.app",
      "role": "manager",
      "restaurant_id": 1,
      "is_active": true,
      "created_at": "2026-11-27T14:00:00Z"
    },
    {
      "id": 3,
      "name": "Demo Staff 1",
      "email": "demo.staff1@smartstock.app",
      "role": "staff",
      "restaurant_id": 1,
      "is_active": true,
      "created_at": "2026-11-27T14:00:00Z"
    }
  ]
}
```

### `POST /api/restaurants/{rid}/users`
Creates user and assigns them to `{rid}` via `restaurant_members`.
- **Roles:** `owner` (`role` in `["manager", "staff"]`), `manager` (`role` must be `"staff"`; requesting `"manager"` returns `403`)
- **Request:**
```json
{
  "name": "Riya Patel",
  "email": "riya@biryanihouse.in",
  "password": "TempPassword123!",
  "role": "staff"
}
```
- **Response `201 Created`:**
```json
{
  "user": {
    "id": 10,
    "name": "Riya Patel",
    "email": "riya@biryanihouse.in",
    "role": "staff",
    "restaurant_id": 1,
    "is_active": true,
    "created_at": "2026-11-27T15:05:00Z"
  }
}
```
- **Errors:** `403` if Manager tries to create a Manager or act on another restaurant; `409` if email already exists.

### `PATCH /api/users/{uid}`
Deactivate/reactivate user or reset password.
- **Roles:** `owner` (any member in owner's restaurants), `manager` (`staff` only in manager's own restaurant; `403` for managers/owners/other restaurants)
- **Request:**
```json
{
  "is_active": false,
  "password": "OptionalNewPassword123!"
}
```
- **Response `200 OK`:**
```json
{
  "user": {
    "id": 10,
    "name": "Riya Patel",
    "email": "riya@biryanihouse.in",
    "role": "staff",
    "restaurant_id": 1,
    "is_active": false,
    "created_at": "2026-11-27T15:05:00Z"
  }
}
```

---

## 5. Daily Entries & Approvals

### `GET /api/restaurants/{rid}/entries?date=&from=&to=&item=`
- **Roles:** `owner` (all), `manager` (all), `staff` (own entries only: `entered_by == current_user.id`)
- **Notes:** When `date=YYYY-MM-DD` is provided, also returns `items_meta` for every active item in `{rid}` (including `yesterday_closing`) so the shared Daily Entry screen (including Staff) can render item cards with pre-filled opening weights without needing `/items`. Cost fields are never included here.
- **Response `200 OK`:**
```json
{
  "entries": [
    {
      "id": 1601,
      "restaurant_id": 1,
      "item_id": 1,
      "item_name": "Chicken",
      "unit": "kg",
      "entry_date": "2026-11-16",
      "opening": 4.5,
      "delivered": 40.0,
      "closing": 3.0,
      "wasted": 1.5,
      "consumption": 40.0,
      "status": "submitted",
      "entered_by": 3,
      "entered_by_role": "staff",
      "approved_by": null,
      "approved_at": null,
      "created_at": "2026-11-16T18:00:00Z",
      "updated_at": "2026-11-16T18:00:00Z"
    }
  ],
  "items_meta": [
    {
      "item_id": 1,
      "name": "Chicken",
      "unit": "kg",
      "shelf_life_days": 1,
      "delivery_gap_days": 1,
      "yesterday_closing": 4.5
    }
  ]
}
```

### `POST /api/restaurants/{rid}/entries`
Bulk save for one date across items.
- **Roles:** `owner`, `manager`, `staff`
- **Rules:**
  - `consumption = opening + delivered - closing - wasted` (computed server-side).
  - Reject with `400` if `consumption < 0` or any quantity `< 0`.
  - Warn (do not block) in `warnings` if `yesterday_closing > 0` and `|opening - yesterday_closing| / yesterday_closing > 0.05`.
  - If an entry already exists for `(rid, item_id, entry_date)`:
    - Reject with `409` if `status == "approved"`.
    - Reject with `403` if `staff` tries to overwrite another user's entry or a past date.
- **Request:**
```json
{
  "entry_date": "2026-11-17",
  "entries": [
    {
      "item_id": 1,
      "opening": 3.0,
      "delivered": 42.0,
      "closing": 4.0,
      "wasted": 1.0
    },
    {
      "item_id": 2,
      "opening": 2.0,
      "delivered": 15.0,
      "closing": 1.5,
      "wasted": 0.5
    }
  ]
}
```
- **Response `201 Created`:**
```json
{
  "entries": [
    {
      "id": 1609,
      "restaurant_id": 1,
      "item_id": 1,
      "item_name": "Chicken",
      "unit": "kg",
      "entry_date": "2026-11-17",
      "opening": 3.0,
      "delivered": 42.0,
      "closing": 4.0,
      "wasted": 1.0,
      "consumption": 40.0,
      "status": "submitted",
      "entered_by": 3,
      "entered_by_role": "staff",
      "approved_by": null,
      "approved_at": null
    }
  ],
  "warnings": [
    {
      "item_id": 1,
      "code": "OPENING_MISMATCH",
      "message": "Opening (3.0) differs from yesterday's closing (4.5) by more than 5%."
    }
  ]
}
```

### `PUT /api/entries/{eid}`
- **Roles:**
  - `staff`: allowed only if `entry.entered_by == user.id`, `entry.status == "submitted"`, and `entry.entry_date == today_in_restaurant_tz` (otherwise `403`).
  - `manager` / `owner`: allowed for entries in accessible restaurant. If `entry.status == "approved"`, `reason` is **mandatory** (`400` if missing/blank); writes `entry_corrections` rows and an `audit_log` entry.
- **Request:**
```json
{
  "opening": 3.0,
  "delivered": 42.0,
  "closing": 4.5,
  "wasted": 1.0,
  "reason": "Recounted cold storage crate"
}
```
- **Response `200 OK`:**
```json
{
  "entry": {
    "id": 1609,
    "restaurant_id": 1,
    "item_id": 1,
    "entry_date": "2026-11-17",
    "opening": 3.0,
    "delivered": 42.0,
    "closing": 4.5,
    "wasted": 1.0,
    "consumption": 39.5,
    "status": "approved",
    "entered_by": 3,
    "entered_by_role": "staff",
    "approved_by": 2,
    "approved_at": "2026-11-17T19:00:00Z"
  },
  "warnings": []
}
```

### `POST /api/restaurants/{rid}/entries/approve`
- **Roles:** `owner`, `manager` (`403` for `staff`)
- **Request (either `date` or `entry_ids`):**
```json
{
  "date": "2026-11-16"
}
```
or
```json
{
  "entry_ids": [1601, 1602, 1603]
}
```
- **Response `200 OK`:**
```json
{
  "approved_count": 3,
  "entry_ids": [1601, 1602, 1603]
}
```

---

## 6. Predictions, Orders, Insights & Reports

### `GET /api/restaurants/{rid}/predictions?date=YYYY-MM-DD`
Defaults `date` to tomorrow in the restaurant's timezone. No cost fields.
- **Roles:** `owner`, `manager` (`403` for `staff`)
- **Response `200 OK`:**
```json
{
  "restaurant_id": 1,
  "target_date": "2026-11-17",
  "has_pending_today": true,
  "weather": {
    "temp_max": 29.4,
    "precipitation": 2.1,
    "heavy_rain": false
  },
  "holiday": {
    "is_holiday": false,
    "name": null,
    "type": "none",
    "verified": true,
    "days_to_next_holiday": 8
  },
  "predictions": [
    {
      "item_id": 1,
      "item_name": "Chicken",
      "unit": "kg",
      "shelf_life_days": 1,
      "approved_days": 197,
      "model": "xgb_pooled",
      "predicted_consumption": 38.5,
      "predicted_waste": 1.4,
      "prep_less_qty": 1.4,
      "prep_less_text": "Prep about 1.4 kg less Chicken tomorrow",
      "message": null
    },
    {
      "item_id": 9,
      "item_name": "New Spice",
      "unit": "kg",
      "shelf_life_days": 30,
      "approved_days": 2,
      "model": "none",
      "predicted_consumption": null,
      "predicted_waste": null,
      "prep_less_qty": null,
      "prep_less_text": null,
      "message": "Not enough data yet"
    }
  ]
}
```

### `GET /api/restaurants/{rid}/orders?date=YYYY-MM-DD`
Defaults `date` to tomorrow in the restaurant's timezone.
- **Roles:** `owner` (includes `cost_per_unit`, `order_value`, `total_order_value`), `manager` (all cost/value keys **omitted**), (`403` for `staff`)
- **Response `200 OK` (Owner):**
```json
{
  "restaurant_id": 1,
  "for_date": "2026-11-17",
  "has_pending_today": true,
  "total_order_value": 12450.0,
  "orders": [
    {
      "item_id": 1,
      "item_name": "Chicken",
      "unit": "kg",
      "order_qty": 42.5,
      "cover_days": 1,
      "need": 39.9,
      "safety": 2.6,
      "usable_stock": 0.0,
      "reason": "Covers 1 day · Tuesday baseline · 2.6 kg buffer · 0 usable leftover",
      "reasons": [
        "Covers 1 day",
        "Tuesday baseline",
        "2.6 kg buffer",
        "0 usable leftover"
      ],
      "cost_per_unit": 240.0,
      "order_value": 10200.0
    }
  ]
}
```
- **Response `200 OK` (Manager — cost redacted):**
```json
{
  "restaurant_id": 1,
  "for_date": "2026-11-17",
  "has_pending_today": true,
  "orders": [
    {
      "item_id": 1,
      "item_name": "Chicken",
      "unit": "kg",
      "order_qty": 42.5,
      "cover_days": 1,
      "need": 39.9,
      "safety": 2.6,
      "usable_stock": 0.0,
      "reason": "Covers 1 day · Tuesday baseline · 2.6 kg buffer · 0 usable leftover",
      "reasons": [
        "Covers 1 day",
        "Tuesday baseline",
        "2.6 kg buffer",
        "0 usable leftover"
      ]
    }
  ]
}
```

### `GET /api/restaurants/{rid}/insights?date=YYYY-MM-DD`
Defaults `date` to tomorrow in the restaurant's timezone. Cached per `(restaurant_id, for_date)`. Never includes cost data.
- **Roles:** `owner`, `manager` (`403` for `staff`)
- **Response `200 OK`:**
```json
{
  "restaurant_id": 1,
  "for_date": "2026-11-17",
  "label": "AI advice (Gemini) — based on SmartStock's predictions",
  "source": "gemini",
  "text": "- Order 42.5 kg Chicken and 16.0 kg Mutton for 1-day cover.\n- Prep about 1.4 kg less Chicken to cut perishable carryover waste.\n- Dry mild weather (29.4 C) keeps demand steady with no holiday spike.\n- Review closing stock before the evening prep batch.",
  "bullets": [
    "Order 42.5 kg Chicken and 16.0 kg Mutton for 1-day cover.",
    "Prep about 1.4 kg less Chicken to cut perishable carryover waste.",
    "Dry mild weather (29.4 C) keeps demand steady with no holiday spike.",
    "Review closing stock before the evening prep batch."
  ]
}
```

### `GET /api/restaurants/{rid}/reports/summary?from=YYYY-MM-DD&to=YYYY-MM-DD`
- **Roles:** `owner` (includes `food_cost`, `waste_cost`, and per-item `food_cost`/`waste_cost`), `manager` (all cost keys **omitted**), (`403` for `staff`)
- **Response `200 OK` (Owner):**
```json
{
  "restaurant_id": 1,
  "from": "2026-11-01",
  "to": "2026-11-16",
  "pending_approvals_count": 24,
  "totals": {
    "consumption_qty": 1240.5,
    "waste_qty": 48.0,
    "food_cost": 185400.0,
    "waste_cost": 7250.0
  },
  "by_item": [
    {
      "item_id": 1,
      "item_name": "Chicken",
      "unit": "kg",
      "consumption_qty": 560.0,
      "waste_qty": 22.5,
      "food_cost": 134400.0,
      "waste_cost": 5400.0
    }
  ],
  "daily_trend": [
    {
      "date": "2026-11-01",
      "consumption_qty": 78.5,
      "waste_qty": 3.0,
      "food_cost": 11820.0,
      "waste_cost": 450.0
    }
  ]
}
```

---

## 7. Audit & Evaluation

### `GET /api/restaurants/{rid}/audit?from=&to=`
- **Roles:** `owner`, `manager` (`403` for `staff`)
- **Response `200 OK`:**
```json
{
  "logs": [
    {
      "id": 12,
      "user_id": 2,
      "restaurant_id": 1,
      "action": "entry_corrected",
      "entity": "daily_entries",
      "entity_id": 1609,
      "detail": {
        "field": "closing",
        "old_value": 4.0,
        "new_value": 4.5,
        "reason": "Recounted cold storage crate"
      },
      "at": "2026-11-17T19:05:00Z"
    }
  ]
}
```

### `GET /api/evaluation`
- **Roles:** `owner` (`403` for `manager`, `staff`)
- **Response `200 OK`:**
```json
{
  "disclaimer": "The demo restaurant's 200-day history is synthetic. Weather and holidays are real.",
  "tables": {
    "forecast_metrics": [
      {
        "item": "Chicken",
        "model": "xgb_pooled",
        "mae": 2.41,
        "rmse": 3.12,
        "wape": 0.068
      }
    ],
    "waste_metrics": [],
    "cold_start": [],
    "order_simulation": []
  },
  "charts": [
    {
      "name": "actual_vs_predicted_chicken",
      "title": "Actual vs Predicted Consumption (Chicken)",
      "url": "/api/evaluation/charts/actual_vs_predicted_chicken.png"
    }
  ],
  "results_markdown": "# SmartStock AI Evaluation Results\n..."
}
```
Static PNG charts generated by Agent A in `results/charts/*.png` are served by Agent B at `GET /api/evaluation/charts/<filename>` (also Owner-only).

---

## 8. Sheet & Document Imports (Addendum F1-A & F1-B)

### `GET /api/restaurants/{rid}/imports/template`
Downloads a pre-filled `.xlsx` workbook with columns `date, item, opening, delivered, closing, wasted` and one sample row per active item in `{rid}`.
- **Roles:** `owner`, `manager`, `staff` (own restaurant)
- **Response `200 OK`:** `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` binary attachment (`smartstock_template_rid_{rid}.xlsx`).

### `POST /api/restaurants/{rid}/imports`
Parses a multipart file upload (`file` field; `.csv`/`.xlsx` <= 5 MB for F1-A; `.pdf`/`.jpg`/`.jpeg`/`.png` <= 10 MB for F1-B) into a preview without saving `daily_entries`.
- **Roles:** `owner`, `manager`, `staff` (own restaurant)
- **Duplicate check:** Identical `(restaurant_id, file_sha256)` returns `409 Conflict` (`DUPLICATE_IMPORT`).
- **Response `201 Created`:**
```json
{
  "import": {
    "id": 4,
    "restaurant_id": 1,
    "filename": "sheet.csv",
    "file_type": "csv",
    "status": "preview",
    "created_at": "2026-11-28T10:00:00Z",
    "rows": [
      {
        "row_index": 0,
        "date": "2026-11-28",
        "raw_item": "chiken",
        "item_id": 1,
        "matched_item_name": "Chicken",
        "match_score": 92.3,
        "unit": "kg",
        "opening": 4.0,
        "delivered": 35.0,
        "closing": 3.0,
        "wasted": 1.0,
        "consumption": 35.0,
        "ai_extracted": false,
        "errors": [],
        "warnings": []
      }
    ],
    "summary": {
      "total": 1,
      "valid": 1,
      "with_errors": 0
    }
  }
}
```
- **Failure for unreadable AI document (F1-B):** returns `422 Unprocessable Entity` with message `"Could not read this document, please enter manually"` (`status="failed"` recorded).

### `POST /api/restaurants/{rid}/imports/{import_id}/commit`
Applies user-corrected rows using standard `daily_entries` validation (Staff: today only; already-approved rows cannot be overwritten; one entry per `(restaurant_id, item_id, entry_date)`). Always saves entries as `submitted`, and writes an `audit_log` row with `action: "import"`.
- **Roles:** `owner`, `manager`, `staff` (own restaurant)
- **Request:**
```json
{
  "rows": [
    {
      "row_index": 0,
      "date": "2026-11-28",
      "item_id": 1,
      "opening": 4.0,
      "delivered": 35.0,
      "closing": 3.0,
      "wasted": 1.0
    }
  ]
}
```
- **Response `200 OK`:**
```json
{
  "import_id": 4,
  "status": "committed",
  "saved_count": 12,
  "skipped_count": 2,
  "skipped": [
    { "row_index": 3, "error": "Staff can only enter stock for today." }
  ],
  "warnings": []
}
```

---

## 9. Today's Prep Plan (Addendum F2)

### `GET /api/restaurants/{rid}/prep-plan?date=YYYY-MM-DD`
Defaults `date` to today in the restaurant's timezone. Never exposes cost fields.
- **Roles:** `owner`, `manager` (`403` for `staff`)
- **Response `200 OK`:**
```json
{
  "restaurant_id": 1,
  "date": "2026-11-28",
  "weather": { "temp_max": 28.4, "precipitation": 0.0, "heavy_rain": false },
  "holiday": { "is_holiday": false, "name": null, "type": "none", "verified": true, "days_to_next_holiday": 27 },
  "items": [
    {
      "item_id": 1,
      "item_name": "Chicken",
      "unit": "kg",
      "shelf_life_days": 1,
      "model": "xgb_pooled",
      "forecast_today": 37.2,
      "waste_adjust": 0.81,
      "prep_qty": 36.5,
      "usable_stock": 0.0,
      "shortfall": 36.5,
      "reason": "Saturday baseline, prep 2% less than forecast waste suggests",
      "message": null
    }
  ]
}
```

---

## 10. Operational Alerts (Addendum F3)

### `GET /api/restaurants/{rid}/alerts?date=YYYY-MM-DD`
Defaults `date` to today in the restaurant's timezone. Evaluated on demand, cached per restaurant per day, excluding rows dismissed by `current_user` for that date. `cost_impact` is included for `owner` and redacted by `redact_costs` for `manager`.
- **Roles:** `owner`, `manager` (`403` for `staff`)
- **Response `200 OK` (Owner):**
```json
{
  "restaurant_id": 1,
  "date": "2026-11-28",
  "count": 1,
  "alerts": [
    {
      "key": "stockout_risk:1",
      "type": "stockout_risk",
      "severity": "high",
      "item_id": 1,
      "title": "Low usable stock for Chicken",
      "detail": "Usable stock (0.0 kg) is below 60% of today's forecast (37.2 kg).",
      "action_hint": "Order or move stock now",
      "target_route": "/orders",
      "cost_impact": 8928.0
    }
  ]
}
```

### `POST /api/restaurants/{rid}/alerts/{key}/dismiss?date=YYYY-MM-DD`
Hides `{key}` for the requesting user on that date.
- **Roles:** `owner`, `manager` (`403` for `staff`)
- **Response `200 OK`:** `{"dismissed": true, "alert_key": "stockout_risk:1", "date": "2026-11-28"}`.

---

## 11. Suppliers & Purchase Orders (Addendum F4)

*(Note: `GET/POST/PUT /api/restaurants/{rid}/items` also accept/return optional `supplier_id` and `supplier_name`.)*

### `GET /api/restaurants/{rid}/suppliers`
- **Roles:** `owner`, `manager` (`403` for `staff`)
- **Response `200 OK`:** `{"suppliers": [{"id": 1, "restaurant_id": 1, "name": "Fresh Poultry", "phone": "919876543210", "whatsapp_phone": "919876543210", "notes": "Morning 6am delivery", "is_active": true}]}`.

### `POST /api/restaurants/{rid}/suppliers` & `PUT /api/restaurants/{rid}/suppliers/{sid}`
- **Roles:** `owner` (`403` for `manager`, `staff`)
- **Request:** `{"name": "Fresh Poultry", "phone": "919876543210", "whatsapp_phone": "919876543210", "notes": "...", "is_active": true}`.
- **Response `201 Created` / `200 OK`:** `{"supplier": { ... }}`.

### `GET /api/restaurants/{rid}/orders/messages?date=YYYY-MM-DD`
Groups suggested orders by supplier (unassigned items under `"No supplier set"`) and formats price-free messages (even for Owner).
- **Roles:** `owner`, `manager` (`403` for `staff`)
- **Response `200 OK`:**
```json
{
  "restaurant_id": 1,
  "for_date": "2026-11-29",
  "groups": [
    {
      "supplier_id": 1,
      "supplier_name": "Fresh Poultry",
      "phone": "919876543210",
      "whatsapp_phone": "919876543210",
      "lines": [
        { "item_id": 1, "item_name": "Chicken", "unit": "kg", "order_qty": 39.0 }
      ],
      "message": "Hi Fresh Poultry, order from Demo Non-Veg Kitchen for 2026-11-29:\n• Chicken – 39 kg\nPlease confirm. – Demo Manager"
    }
  ]
}
```

### `GET /api/restaurants/{rid}/purchase-orders` & `POST /api/restaurants/{rid}/purchase-orders`
Records sent purchase orders with edited quantities, supplier, channel (`whatsapp|sms|copy`), sender, and writes an `audit_log` row.
- **Roles:** `owner`, `manager` (`403` for `staff`)
- **POST Request:**
```json
{
  "supplier_id": 1,
  "for_date": "2026-11-29",
  "channel": "whatsapp",
  "lines": [
    { "item_id": 1, "item_name": "Chicken", "unit": "kg", "qty": 38.0 }
  ]
}
```
- **POST Response `201 Created`:** `{"purchase_order": {"id": 1, "restaurant_id": 1, "supplier_id": 1, "supplier_name": "Fresh Poultry", "for_date": "2026-11-29", "channel": "whatsapp", "lines": [...], "sent_by": 2, "sent_at": "2026-11-28T10:30:00Z"}}`.

---

## 12. Weekly Owner Report (Addendum F5)

### `GET /api/restaurants/{rid}/reports/weekly?week_start=YYYY-MM-DD&format=json|pdf`
Returns JSON summary (or downloadable PDF when `format=pdf`) comparing `[week_start .. week_start+6]` vs the previous 7 days.
- **Roles:** `owner` (`403` for `manager`, `staff`)
- **Response `200 OK` (JSON):**
```json
{
  "restaurant_id": 1,
  "week_start": "2026-11-09",
  "week_end": "2026-11-15",
  "prev_week_start": "2026-11-02",
  "prev_week_end": "2026-11-08",
  "summary": {
    "food_cost": 182450.0,
    "waste_cost": 8120.0,
    "waste_pct_of_food_cost": 4.45
  },
  "consumption_by_item": [
    { "item_id": 1, "item_name": "Chicken", "unit": "kg", "qty": 252.0, "prev_qty": 240.0, "pct_change": 5.0 }
  ],
  "waste_by_item": [
    { "item_id": 1, "item_name": "Chicken", "unit": "kg", "qty": 9.5, "waste_cost": 2280.0 }
  ],
  "top_wasted_items": [],
  "stockout_signals": [
    { "item_id": 1, "item_name": "Chicken", "zero_closing_days": 1 }
  ],
  "forecast_accuracy": {
    "label": "WAPE per item, computed by re-running the forecast for each day using only data available up to the day before",
    "items": [
      { "item_id": 1, "item_name": "Chicken", "unit": "kg", "days": 7, "wape": 0.0485 }
    ]
  },
  "data_discipline": {
    "missing_entry_days": 0,
    "late_approvals": 1,
    "corrections_made": 0
  },
  "orders_sent": [
    { "supplier_name": "Fresh Poultry", "count": 3 }
  ],
  "email_enabled": false
}
```

### `POST /api/restaurants/{rid}/reports/weekly/email`
Emails the weekly PDF when `SMTP_HOST`/`SMTP_USER`/`SMTP_PASSWORD`/`REPORT_FROM` are configured; returns `400` (`SMTP_NOT_CONFIGURED`) otherwise.
- **Roles:** `owner` (`403` for `manager`, `staff`)

---

## 13. SmartScale IoT & Sensor Integration

### Extensions to Existing Resources
- **Restaurant (`GET/POST/PUT/PATCH /api/restaurants...`)**: includes `entry_mode` (`"manual"` | `"sensor"`, default `"manual"`). `PUT/PATCH /api/restaurants/{rid}` accepts `entry_mode` (Owner only).
- **DailyEntry (`GET/POST /api/restaurants/{rid}/entries`, `PUT /api/entries/{eid}`)**:
  - Includes `opening_source` (`"manual"` | `"scale"`), `closing_source` (`"manual"` | `"scale"`), `opening_reading_id`, `closing_reading_id`.
  - `POST /api/restaurants/{rid}/entries` accepts optional `opening_source`, `opening_reading_id`, `closing_source`, `closing_reading_id` per item row. If a scale value differs from the pending/selected reading's `weight_kg` or no matching active reading is provided, the backend falls back cleanly to `"manual"`; otherwise the referenced reading becomes `"used"` with `used_entry_id`, `used_by`, `used_at`.
- **Reports Summary (`GET /api/restaurants/{rid}/reports/summary`)**: when `restaurant.entry_mode == "sensor"`, includes `"sensor"` summary `{ "devices_total": 1, "devices_online": 1, "readings_today": 4, "scale_coverage_pct": 85.7, "devices": [...] }`.
- **Alerts (`GET /api/restaurants/{rid}/alerts`)**: sensor restaurants additionally evaluate:
  - `device_offline` (`medium`): active device without heartbeat for >30 min between `08:00` and `23:00` restaurant local time.
  - `scale_manual_mismatch` (`low`): manual opening/closing value saved while a pending scale reading for the same item/field/date differs by >5%.
  - `readings_not_used` (`low`): pending scale readings older than 6 hours.

### Device Authentication (`X-Device-Token`)
- All `/api/iot/*` routes authenticate via `X-Device-Token: <raw_token>`.
- Token SHA-256 hash is matched against active `devices` (`is_active == true`); missing, invalid, or revoked tokens return `401 UNAUTHORIZED`.
- Rate limited to `60 requests/min` per device (`429 RATE_LIMITED`).

### `GET /api/iot/config`
- **Auth:** `X-Device-Token`
- **Response `200 OK`:**
```json
{
  "device_code": "SCALE-01",
  "restaurant": { "id": 2, "name": "Demo Smart Kitchen", "timezone": "Asia/Kolkata", "entry_mode": "sensor" },
  "items": [ { "id": 9, "name": "Chicken" } ],
  "server_time": "2026-11-29T08:15:00Z"
}
```
*(Active `kg` items of the device's restaurant only; zero cost fields.)*

### `POST /api/iot/readings`
- **Auth:** `X-Device-Token`
- **Request:**
```json
{
  "client_reading_id": "SCALE-01-42",
  "item_id": 9,
  "field": "closing",
  "weight_g": 1500.0,
  "stable": true,
  "measured_at": "2026-11-29T13:12:00Z"
}
```
*(Also accepts `measured_at` as Unix epoch seconds/ms; `0`, null, >2 min future, or >36 h old falls back to `received_at`.)*
- **Validation (`400`):** restaurant `entry_mode == "sensor"`, `item_id` active `kg` item of the device's restaurant, `field ∈ {"opening", "closing"}`, `stable == true`, `0 < weight_g <= 10200`.
- **Response `201 Created`:** `{"reading": { ... }}` (`weight_kg = round(weight_g / 1000, 2)`).
- **Idempotency (`200 OK`):** repeated `(device_id, client_reading_id)` returns `{"reading": { ... }, "duplicate": true}`.
- **Side effects:** writes `audit_log` (`scale_reading_received`) and invalidates operational caches.

### `POST /api/iot/readings/batch`
- **Auth:** `X-Device-Token`
- **Request:** `{"readings": [ ... ]}` (`<= 50` items; returns `400` if `> 50` or not a list).
- **Response `200 OK`:** `{"results": [{"index": 0, "client_reading_id": "SCALE-01-42", "status": "created"|"duplicate"|"error", "reading": {...}, "duplicate": false, "error": "..."}]}`.

### `POST /api/iot/heartbeat`
- **Auth:** `X-Device-Token`
- **Request:** `{"fw_version": "1.2.0", "rssi": -58, "ip": "192.168.1.44", "queued_count": 0}`
- **Response `200 OK`:** `{"server_time": "2026-11-29T08:15:00Z"}`.

### Restaurant Device & Reading Management (JWT Auth)
- `GET /api/restaurants/{rid}/devices` (`owner`, `manager`): lists devices (`token_hash` never returned) with computed `online` (`last_seen_at` within `DEVICE_OFFLINE_MINUTES`, default 30 min), `last_seen_at`, `fw_version`, `rssi`, `ip`, `queued_count`, `is_active`, plus `public_device_url` and `offline_minutes`.
- `POST /api/restaurants/{rid}/devices` (`owner`, sensor restaurant required): registers `{ "device_code": "SCALE-01", "name": "Prep Table Scale" }` → `201 {"device": {...}, "token": "<raw_token_shown_once>", "public_device_url": "...", "secrets_h": "..."}`.
- `PATCH /api/restaurants/{rid}/devices/{did}` (`owner`): updates `name` or `is_active` (revoke/reactivate).
- `POST /api/restaurants/{rid}/devices/{did}/rotate-token` (`owner`): rotates token → `200 {"device": {...}, "token": "<new_raw_token_shown_once>", "public_device_url": "...", "secrets_h": "..."}`.
- `GET /api/restaurants/{rid}/scale-readings?date=YYYY-MM-DD&status=pending` (`owner`, `manager`, `staff`): lists readings filtered by `date` and optional `status`.
- `POST /api/restaurants/{rid}/scale-readings/{reading_id}/dismiss` (`owner`, `manager`, `staff`): marks a `pending` reading `"dismissed"` (`409` if already `"used"`).
