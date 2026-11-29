# SmartStock AI

Multi-restaurant kitchen inventory, ML demand & waste forecasting, and smart order suggestion platform with strict role-based isolation (**Owner**, **Manager**, **Staff**), shipped as a mobile-first web app and a Capacitor Android APK.

> **Data Disclaimer:** The demo restaurant's 200-day history is **synthetic** (generated reproducibly with `SEED=42`). Weather forecasts/archives (Open-Meteo) and public holidays (Nager.Date) are **real**.

---

## Architecture

```mermaid
flowchart LR
    Web["React 18 Web App (390px mobile-first)"] --> API["Flask API + RBAC & Isolation"]
    APK["Capacitor 6 Android APK"] --> API
    API --> DB[("SQLite (local) / Postgres (DATABASE_URL)")]
    API --> ML["Pooled XGBoost + Order Engine (models_store/)"]
    API --> Ext["Open-Meteo & Nager.Date (cached in external_cache)"]
    API --> LLM["Gemini Advice (google-genai) + Template Fallback"]
```

---

## 5-Command Local Setup

```bash
# 1. Install Python dependencies and initialize database tables
make setup

# 2. Seed the 200-day synthetic demo restaurant + Test Owner B
make data

# 3. Train pooled XGBoost consumption & waste models
make train

# 4. Generate paper evaluation tables, 300 dpi charts, and RESULTS.md
make results

# 5. Start the Flask API (port 5000) and Vite frontend (port 5173)
make api   # terminal 1
make web   # terminal 2
```

*(On Windows without `make`, run the equivalent commands in [Makefile](Makefile): `python -m pip install -r requirements.lock`, `python -c "from backend.db import init_db; init_db()"`, `python -m backend.seed.demo`, `python -m backend.ml.train`, `python -m backend.ml.evaluate`, `python -m backend.app`, and `cd frontend && npm install && npm run dev`.)*

---

## Environment & Gemini API Key

Copy `.env.example` to `.env` and fill in your values (never commit `.env`):

```env
GEMINI_API_KEY=your-google-ai-studio-key
DATABASE_URL=sqlite:///smartstock.db
```

- Obtain a `GEMINI_API_KEY` from Google AI Studio.
- If `GEMINI_API_KEY` is omitted or unreachable, `/api/restaurants/{rid}/insights` automatically falls back to a deterministic 4-bullet template summary using only the pre-computed quantities (never exposing cost fields to Managers).

---

## Phone Access (LAN IP & Android APK)

1. Ensure the Flask API is listening on `0.0.0.0:5000` (`python -m backend.app`).
2. Find your laptop's LAN IP (`ipconfig` on Windows / `ifconfig` on macOS/Linux, e.g. `192.168.1.42`).
3. On the **Login** screen of the web app or Android APK, expand **Server & Mode Settings**, enter `http://<YOUR_LAN_IP>:5000`, and tap **Save** (persisted via Capacitor Preferences).
4. Cleartext HTTP for LAN traffic is enabled in `mobile/capacitor.config.json` and `mobile/android/app/src/main/AndroidManifest.xml`.
5. Build the Android debug APK from `mobile/`:
   ```bash
   cd frontend && npm run build
   cd ../mobile && npx cap sync android
   cd android && ./gradlew assembleDebug
   ```
   Output APK: `mobile/android/app/build/outputs/apk/debug/app-debug.apk`.

---

## Cloud Deployment (Render + Postgres)

- Defined in `render.yaml` (`region: singapore`, `healthCheckPath: /api/health`).
- Set `DATABASE_URL` to the **Supabase Session pooler** URI on **port 5432** with `?sslmode=require` (so owner sign-ups survive Render restarts). Do **not** use the direct `db.<ref>.supabase.co` host (IPv6-only on free tier, unreachable from Render IPv4) and do **not** use the Transaction pooler on port 6543.
- Set `CORS_ORIGINS` explicitly in production (do **not** use `*`): include your Render URL plus the Capacitor Android APK origin (`androidScheme: "http"`):
  `http://localhost,https://<your-render-service>.onrender.com` (add `https://localhost,capacitor://localhost` if needed).
- Set `VITE_DEMO_*` in Render env vars (`sync: false` in `render.yaml`) so Vite embeds them during the `npm run build` step if demo quick-fill is enabled.
- Flask serves the built React app from `frontend/dist/` on the same origin; in `FLASK_ENV=production`, startup auto-seeding is disabled, so seed Postgres upfront via `python -m backend.seed.demo`.
- Cloud URL: `https://<your-render-service>.onrender.com` (configure after connecting your repo on Render).

---

## Reproducibility Note

Pinned runtime versions recorded in [`requirements.lock`](requirements.lock) for evaluation and model artifacts (`SEED=42`):

- **Python:** `3.12.10`
- **xgboost:** `3.4.1`
- **scikit-learn:** `1.9.0`
- **pandas:** `3.0.5`
- **numpy:** `2.5.2`
