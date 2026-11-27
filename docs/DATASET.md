# SmartStock AI — Dataset Documentation

> **Synthetic Data Statement:** The 200-day inventory history for **Demo Non-Veg Kitchen** (`2026-05-01` → `2026-11-16`) is **100% synthetic**, generated deterministically with `SEED=42` by [demo.py](file:///c:/Users/Veera/Downloads/mlstock/backend/seed/demo.py). Weather (`temp_max`, `precipitation`) from Open-Meteo Archive API and public holidays (Calendarific / Python `holidays` package / YAML fallback) are **real**.

---

## Accounts & Restaurants Created

- **Demo Owner:** `demo.owner@smartstock.app` (password from `DEMO_OWNER_PASSWORD`)
- **Demo Restaurant:** `Demo Non-Veg Kitchen` (`DEMO_CITY`, default `Hyderabad`, `IN`, geocoded via Open-Meteo)
- **Demo Manager:** `demo.manager@smartstock.app` (password from `DEMO_MANAGER_PASSWORD`)
- **Demo Staff:** `demo.staff1@smartstock.app`, `demo.staff2@smartstock.app` (password from `DEMO_STAFF_PASSWORD`)
- **Isolation & Cold-Start Account:** `Test Owner B` (`owner.b@smartstock.app`) owning `Owner B Empty Kitchen` (`Mumbai`, `IN`, 1 item, 0 entries).

---

## Kitchen Items (8)

| Item | Unit | Shelf Life (days) | Delivery Gap (days) | Cost / Unit (₹) | Base Daily Consumption | Category |
|---|---|---|---|---|---|---|
| Chicken | kg | 1 | 1 | 240.0 | 36.0 | meat |
| Mutton | kg | 1 | 1 | 720.0 | 15.0 | meat |
| Fish | kg | 1 | 1 | 380.0 | 12.0 | meat |
| Eggs | pcs | 7 | 3 | 7.0 | 140.0 | non_meat |
| Rice | kg | 180 | 7 | 68.0 | 28.0 | staple |
| Cooking oil | L | 90 | 7 | 145.0 | 9.0 | staple |
| Onion | kg | 14 | 3 | 42.0 | 16.0 | veg |
| Tomato | kg | 5 | 2 | 38.0 | 14.0 | veg |

---

## Generative Process Parameters

1. **Date Window:** `2026-05-01` → `2026-11-16` (`200` days; `1,600` item-day slots). Last `3` days (`2026-11-14` → `2026-11-16`) are `status = "submitted"`; earlier days are `status = "approved"`.
2. **True Consumption:**
   $$\text{consumption} = \text{base} \times f_{\text{dow}} \times f_{\text{holiday}} \times f_{\text{weather}} \times (1 + 0.0005 \cdot t) \times \exp(\varepsilon), \quad \varepsilon \sim \mathcal{N}(0, \sigma^2)$$
   - **Day-of-week (`f_dow`):** Mon `0.95`, Tue `0.85` (meat) / `0.92` (non-meat), Wed `0.95`, Thu `0.90` (meat) / `0.95` (non-meat), Fri `1.05`, Sat `1.20`, Sun `1.35`.
   - **Holiday (`f_holiday`):** `non_veg_peak` (`1.40` meat, `1.80` Mutton on Bakrid, `1.15` non-meat), `non_veg_dip` (`0.60` meat, `1.00` non-meat), `general` (`1.15`).
   - **Weather (`f_weather`):** `× 0.90` when `precipitation > 10 mm`; `× 0.95` when `temp_max > 38 °C`.
   - **Noise (`σ`):** `0.10` for meat (`Chicken`, `Mutton`, `Fish`), `0.07` for other items.
3. **Deliveries:** Scheduled every `delivery_gap_days` using trailing 7-day average consumption × `delivery_gap_days` × `Uniform(1.02, 1.15)` minus carried stock.
4. **Waste:** `2%–6%` handling waste + occasional `10%–25%` waste spikes (`SPIKE_RATE = 0.03`) + `75%–95%` spoilage of leftover stock when `shelf_life_days <= 1`.
5. **Inventory Identity & Entry Noise:**
   - Opening equals prior closing with `±2%` count error on `5%` of days (`COUNT_ERROR_RATE = 0.05`).
   - Quantities rounded to `0.5 kg` (`kg`) or `1` (`L`, `pcs`).
   - `consumption = opening + delivered - closing - wasted >= 0` holds strictly on every row.
   - `3%` of item-days omitted as missing entries (`MISSING_DAY_RATE = 0.03`, excluding final 4 days).
