# SmartStock × SmartScale integration spec

Save in the SmartStock repo root as `SCALE_INTEGRATION.md`. The backend and app parts (Part 1) are for Antigravity. The firmware parts (Part 2) are done by hand in the `smartscale` PlatformIO project.

**Decisions this spec is built on**
- Two kinds of restaurant: **manual** (staff type everything, as today) and **sensor-equipped** (the ESP32 scale measures kg items).
- The scale **pushes** readings to SmartStock using a **device token**. It works against the laptop (HTTP on Wi-Fi/hotspot) and Render (HTTPS).
- The scale fills **Opening** and **Closing** only. Delivered and wasted stay typed.
- **kg items only** go on the scale. Eggs (pcs) and oil (L) stay manual, even in the sensor restaurant.
- Container weight is removed with the scale's **Tare** button (already built).
- A reading never saves stock by itself. It shows on Daily Entry, and **staff tap "Use"**, then save, then the manager approves, exactly like today.
- The scale keeps its **local list and CSV as an offline backup**, and queues readings until SmartStock confirms them.

---

## Part 1: SmartStock backend and app (Antigravity)

Rules: don't touch `results/` (tag `results-v1`), the evaluation dataset or `models_store/`. Tests stay offline. Never test against the real demo DB. Update `docs/API_CONTRACT.md` first.

### 1.1 Data model

```
restaurants.entry_mode          TEXT  'manual' | 'sensor'   default 'manual'

devices(
  id, restaurant_id → restaurants, device_code TEXT ("SCALE-01"), name,
  token_hash TEXT (bcrypt/sha256 of the token, never the token itself),
  is_active BOOL, created_by, created_at,
  last_seen_at, fw_version, rssi, ip, queued_count INT,
  UNIQUE(restaurant_id, device_code))

scale_readings(
  id, restaurant_id, device_id → devices, item_id → items,
  field TEXT 'opening' | 'closing',
  weight_g REAL, weight_kg REAL,                 -- weight_kg = round(weight_g/1000, 2)
  stable BOOL,
  client_reading_id TEXT,                        -- idempotency, unique per device
  measured_at TIMESTAMPTZ NULL,                  -- device clock (NTP), may be null
  received_at TIMESTAMPTZ,                       -- server clock
  entry_date DATE,                               -- restaurant-local date from measured_at (or received_at)
  status TEXT 'pending' | 'used' | 'dismissed',
  used_entry_id → daily_entries NULL, used_by NULL, used_at NULL,
  UNIQUE(device_id, client_reading_id))

daily_entries.opening_source    TEXT 'manual' | 'scale'  default 'manual'
daily_entries.closing_source    TEXT 'manual' | 'scale'  default 'manual'
daily_entries.opening_reading_id / closing_reading_id  → scale_readings NULL
```
RLS: add the new tables to the existing `init_db()` RLS step.

### 1.2 Device API (token auth, separate from user JWT)

Header: `X-Device-Token: <token>`. Look up the active device by token hash; on failure return 401. Rate limit 60 requests/min per device. No CORS needed (device-to-server).

| Method | Path | Body / result |
|---|---|---|
| GET | `/api/iot/config` | `{device_code, restaurant:{id,name,timezone}, items:[{id,name}], server_time}`, active **kg** items of the device's restaurant only |
| POST | `/api/iot/readings` | `{client_reading_id, item_id, field, weight_g, stable, measured_at}` → `201 {reading}`; repeated `client_reading_id` → `200 {reading, duplicate:true}` |
| POST | `/api/iot/readings/batch` | `{readings:[…]}` (≤ 50, for flushing the offline queue) → per-row result |
| POST | `/api/iot/heartbeat` | `{fw_version, rssi, ip, queued_count}` → `{server_time}` |

Validation on `readings` (400 with a clear message):
- restaurant must be `entry_mode = 'sensor'`
- `item_id` belongs to the device's restaurant, is active and `unit = 'kg'`
- `field ∈ {opening, closing}`, `stable == true`
- `0 < weight_g ≤ 10200` (the device's capacity + 2%)
- `measured_at` in the past 36 h and not in the future (2 min allowance); otherwise ignore it and use `received_at`
- `entry_date` = restaurant-local date of `measured_at` (or `received_at`)

Each accepted reading writes `audit_log` (`scale_reading_received`) and invalidates the alerts and prep cache for that restaurant.

### 1.3 Owner and manager screens

- **Restaurant settings** (Owner): "Entry mode: Manual / Sensor-equipped".
- **Devices** page (Owner, sensor restaurants only):
  - Register device → enter code (`SCALE-01`) and name → **token shown once**, with a copy button and a ready-to-paste `secrets.h` snippet (URL + token).
  - List: name, online/offline (online = heartbeat in the last 2 min), last seen, firmware, signal, queued count.
  - Revoke / regenerate token.
- Managers can view the device status but can't register or revoke.

### 1.4 Daily Entry (sensor restaurant)

- For each **kg item**, show today's latest **pending** readings per field:
  `⚖ Scale · Closing 1.50 kg · 18:42 · SCALE-01   [Use]  [Dismiss]`
- **Use** fills the field with `weight_kg` (2 decimals) and marks the field "from scale". On Save, the entry stores `*_source='scale'` and `*_reading_id`, and the reading becomes `used`.
- If the staff member edits a scale-filled value by hand before saving, the source becomes `manual` and the reading stays `pending`.
- Readings refresh every 5 s while the screen is open (polling `GET /api/restaurants/{rid}/scale-readings?date=…&status=pending`).
- Non-kg items show no scale row. In manual restaurants nothing changes.
- Approvals and history show a small **"Scale"** badge on fields that came from the scale.

### 1.5 Owner overview and alerts

- Overview card (sensor restaurants): device status, readings today, **% of kg opening/closing values measured by scale this week**.
- New alerts (sensor restaurants only):
  - `device_offline`: no heartbeat for more than 30 min between 08:00 and 23:00 → medium
  - `scale_manual_mismatch`: a manual value saved while a pending scale reading for the same item/field/date differs by more than 5% → low ("check which is right")
  - `readings_not_used`: pending readings older than 6 h → low

### 1.6 Demo data

- Add a second demo restaurant **"Demo Smart Kitchen"** (`entry_mode='sensor'`, same city and items) with its own manager and staff (`demo.manager2@`, `demo.staff3@`; passwords from `.env`).
- 200-day history generated the same way, with `opening_source/closing_source='scale'` for kg items, manual for eggs and oil.
- Pre-register device `SCALE-01` for it. Its token comes from `DEMO_SCALE_TOKEN` in `.env` (never committed); `reset_demo.ps1` prints whether the token is set and the device's last-seen time.
- `reset_demo` keeps both demo restaurants, clears readings, and leaves today empty in both.
- **Keep the paper's evaluation untouched.** The new restaurant is app/demo data only and is not part of `results-v1`.

### 1.7 Tests (offline)
- Missing or invalid token → 401; revoked token → 401.
- Device of restaurant A posting an item of restaurant B → 400.
- Non-kg item, unstable reading, weight out of range, wrong field → 400.
- Same `client_reading_id` twice → one row, second call 200 duplicate.
- Batch with mixed valid/invalid rows → per-row results.
- Manual restaurant → readings refused; Daily Entry shows no scale rows.
- Staff "Use" + Save → entry `closing_source='scale'`, reading `used`; editing the value afterwards → `manual`.
- Measured_at in the future or more than 36 h old → received_at used.
- Device offline alert fires and clears; mismatch alert fires.
- Heartbeat updates status; owner sees the token only at creation.

---

## Part 2: SmartScale firmware (done by hand)

### 2.1 Secrets out of git
Create `include/secrets.h` (add it to `.gitignore`) and remove the Wi-Fi values from `config.h`:
```cpp
#pragma once
#define WIFI_SSID        "your-wifi"
#define WIFI_PASS        "your-password"
#define SMARTSTOCK_URL   "http://192.168.x.x:5000"     // laptop, or https://<app>.onrender.com
#define DEVICE_TOKEN     "paste-token-from-Devices-page"
```
Also add `.pio/` to `.gitignore`.

### 2.2 Config sync (item list)
- On boot (after Wi-Fi) and every 10 min: `GET {SMARTSTOCK_URL}/api/iot/config` with the token.
- Save the response to LittleFS `/config.json`, so the dropdown still works offline.
- Show the restaurant name on the dashboard and the OLED.

### 2.3 Dashboard change (`data/index.html`, `data/app.js`)
- Replace the free-text "item name" box with an **item dropdown** (from `/config.json`, served by a new local endpoint `GET /api/smartstock/config`) and an **Opening / Closing** toggle.
- Keep Capture → Save as it is. The local endpoint now takes `{item_id, item_name, field, weight}`.
- Show the sync state per saved row: `Synced ✓`, `Queued`, `Rejected: <reason>`.

### 2.4 Outbox (offline-safe sending)
- On local save, also append to `/outbox.json`: `{client_reading_id, item_id, field, weight_g, measured_at}`.
  - `client_reading_id` = `DEVICE_ID-<NVS counter>`: a counter stored in Preferences, incremented on every save, so it is unique across reboots.
  - `measured_at` = NTP epoch in ms, or `0` if time isn't set (the server then uses its own time).
- A sender in `loop()` (or a FreeRTOS task), **never inside an async web handler**:
  - every 3 s, if Wi-Fi is up and the outbox isn't empty, send up to 20 rows to `/api/iot/readings/batch`
  - on `201/200`: remove sent rows, mark local items "Synced ✓"
  - on `400`: remove the row, mark it "Rejected: <message>" (it will never succeed)
  - on network error / `5xx` / `429`: keep the rows, back off 5 s → 15 s → 60 s
- Write `/outbox.json` with the same temp-file-then-rename pattern as `/inventory.json`.
- In hotspot (AP) mode there's no internet: keep queuing and send once back on the network.

### 2.5 Heartbeat
Every 60 s: `POST /api/iot/heartbeat` with `fw_version`, `rssi`, `ip` and the queue length.

### 2.6 HTTP vs HTTPS
- Laptop: `HTTPClient` over plain HTTP.
- Render: `WiFiClientSecure` + `HTTPClient`. For the demo, `client.setInsecure()` works (no certificate check). For anything beyond a demo, pin the root CA instead.
- HTTPS uses about 40 KB of RAM per connection, so open one connection at a time and close it after each batch.

Minimal sender sketch:
```cpp
#include <HTTPClient.h>
#include <WiFiClientSecure.h>

bool postJson(const String& path, const String& body, int& code, String& resp) {
  HTTPClient http;
  WiFiClientSecure secure;
  bool https = String(SMARTSTOCK_URL).startsWith("https");
  if (https) { secure.setInsecure(); http.begin(secure, String(SMARTSTOCK_URL) + path); }
  else       { http.begin(String(SMARTSTOCK_URL) + path); }
  http.setTimeout(8000);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Token", DEVICE_TOKEN);
  code = http.POST(body);
  resp = code > 0 ? http.getString() : "";
  http.end();
  return code > 0;
}
```

### 2.7 OLED
Footer adds the sync state: `SYNC OK`, `QUEUED 3`, `NO SERVER`. The top line shows the selected item and field (`Chicken · CLOSING`).

---

## Part 3: Test plan (end to end)

| # | Test | Expected |
|---|---|---|
| 1 | Register SCALE-01 on Demo Smart Kitchen, paste token, boot | Device shows "online" within 2 min; dropdown lists kg items only |
| 2 | Tare an empty tub, weigh chicken, choose Chicken · Closing, Save | Daily Entry (staff) shows "Scale · Closing x.xx kg [Use]" within ~5 s |
| 3 | Tap Use → Save → manager approves | Entry saved with Scale badge; reading marked used; audit log has both |
| 4 | Edit the value by hand before saving | Saved as manual; reading stays pending; mismatch alert if > 5% apart |
| 5 | Turn the laptop server off, save 3 readings, turn it back on | OLED shows QUEUED 3, then SYNC OK; readings appear once each (no duplicates) |
| 6 | Reboot the scale while readings are queued | Queue survives; still sent once |
| 7 | Revoke the device token | Scale shows "Rejected: unauthorised"; no new readings accepted |
| 8 | Manual restaurant (Demo Non-Veg Kitchen) | No scale rows, no device page, everything as before |
| 9 | Point SMARTSTOCK_URL at Render (HTTPS) | Same as tests 1–3 |
| 10 | Unplug the HX711 DT wire | Scale shows SENSOR FAULT; nothing is sent |
| 11 | Known-weight test (5 weights × 10 readings) via the scale's CSV | Accuracy table for the paper |
