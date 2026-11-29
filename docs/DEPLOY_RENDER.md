# Deploying SmartStock AI on Render + Supabase

This guide covers running **SmartStock AI** in the cloud so the Android APK and web app work over mobile data from anywhere (no laptop or Wi-Fi hotspot required).

---

## Database Notes (Supabase + RLS)

1. **Always use the Supabase Session pooler (port `5432`)** with `?sslmode=require`:
   ```text
   postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
   ```
   - Do **not** use the direct `db.<ref>.supabase.co` host (IPv6-only on Supabase free tier; Render free tier connects over IPv4 and fails with network/connection errors).
   - Do **not** use the Transaction pooler on port `6543` (incompatible with SQLAlchemy session-level behavior).
   - SmartStock automatically normalizes `postgres://` to `postgresql+psycopg2://`, preserves `?sslmode=require`, and configures `pool_pre_ping=True`, `pool_recycle=280`, `pool_size=5`, `max_overflow=2`.

2. **Row Level Security (RLS) on Supabase:**
   - `init_db()` enables `ROW LEVEL SECURITY` on every table in PostgreSQL (blocking unauthenticated Supabase `anon`/`authenticated` Data API access).
   - When `DATABASE_URL` connects via the Session pooler as `postgres.<ref>`, that role owns the created tables and has `BYPASSRLS`, so the Flask backend reads and writes all tables normally.
   - If you connect as a restricted non-owner Postgres role without `BYPASSRLS`, reads return 0 rows and inserts fail with `new row violates row-level security policy`. Confirm in **Supabase > SQL Editor**:
     ```sql
     SELECT current_user, rolsuper, rolbypassrls
     FROM pg_roles
     WHERE rolname = current_user;
     ```
     If `rolbypassrls` is `false` and tables are not owned by your app role, run this in **Supabase > SQL Editor** (replace `YOUR_APP_ROLE` with your database role):
     ```sql
     DO $$
     DECLARE t text;
     BEGIN
       FOR t IN SELECT unnest(ARRAY[
         'users','restaurants','restaurant_members','suppliers','items',
         'daily_entries','entry_corrections','predictions','order_suggestions',
         'external_cache','insights','audit_log','imports','purchase_orders',
         'alert_dismissals','devices','scale_readings'
       ])
       LOOP
         EXECUTE format('ALTER TABLE public.%I OWNER TO %I', t, 'YOUR_APP_ROLE');
       END LOOP;
     END $$;
     ```

---

## Step-by-Step Cloud Setup (User Steps)

1. **Get your Supabase Session pooler URI:**
   - Open your Supabase project > **Connect** > select **Session pooler** (port `5432`), copy the URI, and append `?sslmode=require` (if not already present).

2. **Seed the cloud database once from your laptop:**
   ```powershell
   $env:DATABASE_URL = "<your-supabase-session-pooler-uri-with-?sslmode=require>"
   .\scripts\seed_cloud.ps1
   ```
   - When prompted, type `RESET CLOUD` to confirm wiping and seeding both demo kitchens, items, suppliers, users, 200-day history, and sequence resets.
   - Clear `$env:DATABASE_URL` afterward if you want to switch back to local SQLite (`Remove-Item Env:DATABASE_URL`).

3. **Create the Render Blueprint (`render.yaml`):**
   - In Render Dashboard > **New** > **Blueprint** > connect your private GitHub repository (`Veera03122005/stock-ml`, branch `master`) using `render.yaml` (Singapore region, `gunicorn`, `buildCommand` runs `init_db()` only with no startup seeding).
   - Set these environment variables in Render (`sync: false` in `render.yaml`):
     - `DATABASE_URL` — Supabase Session pooler URI (port `5432`, with `?sslmode=require`)
     - `CORS_ORIGINS` — `http://localhost,https://<app>.onrender.com` (`http://localhost` is required because Capacitor `androidScheme` is `"http"`)
     - `GEMINI_API_KEY` — your Google AI Studio API key
     - `GEMINI_MODEL` — `gemini-3-flash-preview`
     - `CALENDARIFIC_API_KEY` — your Calendarific API key
     - `DEMO_OWNER_PASSWORD`, `DEMO_MANAGER_PASSWORD`, `DEMO_STAFF_PASSWORD` — strong non-default passwords matching what you seeded in Step 2
     - `VITE_DEMO_MODE`, `VITE_DEMO_OWNER_EMAIL`, `VITE_DEMO_OWNER_PASSWORD`, `VITE_DEMO_MANAGER_EMAIL`, `VITE_DEMO_MANAGER_PASSWORD`, `VITE_DEMO_STAFF_EMAIL`, `VITE_DEMO_STAFF_PASSWORD` (embedded during the Vite production build)
     - Optional SmartScale settings: `DEVICE_OFFLINE_MINUTES` (e.g. `30`), `PUBLIC_DEVICE_URL` (e.g. `https://<app>.onrender.com`)

4. **Deploy and verify `/api/health`:**
   - Wait for the Render deploy to go live, then open:
     ```text
     https://<app>.onrender.com/api/health
     ```
   - Confirm `"status": "ok"`, `"db": "ok"`, `"db_dialect": "postgresql"`, all three `"models"` values `true`, and `"gemini": "ok"`.

5. **Run the cloud smoke test from your laptop:**
   ```powershell
   .\scripts\smoke_cloud.ps1 -BaseUrl https://<app>.onrender.com
   ```

6. **Build and install the Android APK pointed at Render:**
   - Create `frontend/.env.production` (git-ignored; use `frontend/.env.production.example` as a template) with:
     ```env
     VITE_API_BASE_URL=https://<app>.onrender.com
     ```
     (plus any `VITE_DEMO_*` keys if demo quick-fill is enabled).
   - Build and install the APK:
     ```powershell
     .\scripts\build_apk.ps1
     ```

7. **Verify on mobile data:**
   - On your phone, turn **Wi-Fi off** and enable **mobile data**.
   - Open SmartStock AI and log in as **staff**, **manager**, and **owner**.

---

## Troubleshooting

| Symptom | Likely Cause | Fix |
|---|---|---|
| **502 / boot fail** on Render | `validate_production_config()` rejected default `SECRET_KEY`, `JWT_SECRET`, `DEMO_*_PASSWORD`, or `*` in `CORS_ORIGINS`, or missing dependency/port bind | Check Render deploy logs for `Production configuration error: ...`. Ensure `SECRET_KEY`/`JWT_SECRET` generated cleanly, `CORS_ORIGINS` does not contain `*`, and `DEMO_*_PASSWORD` env vars are non-default. |
| **DB connection refused / IPv6** | Used direct `db.<ref>.supabase.co:5432` (IPv6 only) or port `6543` transaction pooler, or missing `?sslmode=require` | Switch `DATABASE_URL` to Supabase **Session pooler** (`*.pooler.supabase.com:5432`) and append `?sslmode=require`. |
| **CORS blocked in APK** | `CORS_ORIGINS` only listed `https://...` and omitted `http://localhost` (Capacitor `androidScheme: "http"`) | Set `CORS_ORIGINS=http://localhost,https://<app>.onrender.com` on Render and redeploy. |
| **Cold start** timeout or delay on first tap | Render free tier spins down after inactivity and takes 30–60 s to wake up | The app automatically shows `"Server is waking up, this can take up to a minute"` after 5 s and retries with backoff for up to 90 s before failing. |
| **Gemini fallback** (`Insights source: template` / `"gemini": "fallback:..."`) | Missing/invalid `GEMINI_API_KEY`, invalid `GEMINI_MODEL`, network timeout, or free-tier `429 RESOURCE_EXHAUSTED` quota limit | Check `/api/health` `"gemini"` field (`fallback:quota`, `fallback:auth error`, `fallback:model not found`, `fallback:missing key`, `fallback:timeout`) and Render logs (`Gemini insights fallback ...`). |
