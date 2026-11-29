import { getDefaultApiBaseUrl, getPref, setPref } from "../lib/storage";
import type {
  AlertsResponse,
  AuditLogItem,
  DailyEntry,
  Device,
  EvaluationResponse,
  GeocodeCandidate,
  ImportCommitResponse,
  ImportPreviewResponse,
  ImportRowPreview,
  InsightsResponse,
  Item,
  ItemMeta,
  OrderMessagesResponse,
  OrdersResponse,
  PredictionsResponse,
  PrepPlanResponse,
  PurchaseOrderRecord,
  ReportSummaryResponse,
  Restaurant,
  Role,
  ScaleReading,
  Supplier,
  User,
  WeeklyReportResponse,
} from "../types";
import {
  MOCK_AUDIT,
  MOCK_ENTRIES,
  MOCK_EVALUATION,
  MOCK_GEOCODE,
  MOCK_INSIGHTS,
  MOCK_ITEMS,
  MOCK_ITEMS_META,
  MOCK_ORDERS,
  MOCK_PREDICTIONS,
  MOCK_REPORT_SUMMARY,
  MOCK_RESTAURANTS,
  MOCK_TEAM,
  MOCK_USERS_BY_ROLE,
} from "./mocks";

const KEY_BASE_URL = "smartstock_api_base_url";
const KEY_TOKEN = "smartstock_jwt_token";
const KEY_USE_MOCKS = "smartstock_use_mocks";
const MOCKS_ENABLED = import.meta.env.VITE_ENABLE_MOCKS === "true";

export const WAKE_UP_MESSAGE = "Server is waking up, this can take up to a minute";
const COLD_START_SLOW_MS = 5000;
const COLD_START_MAX_WAIT_MS = 90000;
const COLD_START_BACKOFF_MS = [2000, 4000, 6000, 8000, 10000];

let memBaseUrl = getDefaultApiBaseUrl();
let memToken: string | null = null;
let memUseMocks = false;
let firstApiCallCompleted = false;
let wakeActiveCount = 0;

type WakeListener = (waking: boolean, message: string | null) => void;
const wakeListeners = new Set<WakeListener>();

export function subscribeWakeStatus(listener: WakeListener): () => void {
  wakeListeners.add(listener);
  listener(wakeActiveCount > 0, wakeActiveCount > 0 ? WAKE_UP_MESSAGE : null);
  return () => {
    wakeListeners.delete(listener);
  };
}

function setWakeSignal(active: boolean): () => void {
  if (!active) return () => {};
  wakeActiveCount += 1;
  for (const fn of wakeListeners) fn(true, WAKE_UP_MESSAGE);
  let released = false;
  return () => {
    if (released) return;
    released = true;
    wakeActiveCount = Math.max(0, wakeActiveCount - 1);
    const isWaking = wakeActiveCount > 0;
    for (const fn of wakeListeners) fn(isWaking, isWaking ? WAKE_UP_MESSAGE : null);
  };
}

export async function initApiConfig(): Promise<{ baseUrl: string; token: string | null; useMocks: boolean }> {
  const savedUrl = await getPref(KEY_BASE_URL);
  const savedToken = await getPref(KEY_TOKEN);
  const savedMock = await getPref(KEY_USE_MOCKS);
  if (savedUrl) memBaseUrl = savedUrl;
  if (savedToken) memToken = savedToken;
  memUseMocks = MOCKS_ENABLED && savedMock === "true";
  return { baseUrl: memBaseUrl, token: memToken, useMocks: memUseMocks };
}

export function getApiBaseUrl(): string {
  return memBaseUrl;
}

export async function setApiBaseUrl(url: string): Promise<void> {
  memBaseUrl = url.replace(/\/+$/, "");
  await setPref(KEY_BASE_URL, memBaseUrl);
}

export function getToken(): string | null {
  return memToken;
}

export async function setToken(token: string | null): Promise<void> {
  memToken = token;
  if (token) {
    await setPref(KEY_TOKEN, token);
  } else if (typeof localStorage !== "undefined") {
    localStorage.removeItem(KEY_TOKEN);
  }
}

export function isMockMode(): boolean {
  return memUseMocks;
}

export async function setMockMode(enabled: boolean): Promise<void> {
  memUseMocks = MOCKS_ENABLED && enabled;
  await setPref(KEY_USE_MOCKS, memUseMocks ? "true" : "false");
}

export class ApiError extends Error {
  status: number;
  code: string;
  details: Record<string, unknown>;

  constructor(status: number, code: string, message: string, details: Record<string, unknown> = {}) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

function sleepMs(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function rawRequestOnce<T>(path: string, init: RequestInit = {}, timeoutMs = 20000): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string> | undefined),
  };
  if (memToken) {
    headers.Authorization = `Bearer ${memToken}`;
  }
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  let resp: Response;
  try {
    resp = await fetch(`${memBaseUrl}${path}`, { ...init, headers, signal: ctrl.signal });
  } catch (err) {
    const msg =
      err instanceof Error && err.name === "AbortError"
        ? "Request timed out checking server."
        : err instanceof Error
        ? err.message
        : "Network error";
    throw new ApiError(0, "NETWORK_ERROR", msg);
  } finally {
    clearTimeout(timer);
  }
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const err = data?.error || {};
    throw new ApiError(resp.status, err.code || "HTTP_ERROR", err.message || `Request failed (${resp.status})`, err.details || {});
  }
  return data as T;
}

async function request<T>(path: string, init: RequestInit = {}, timeoutMs = 20000): Promise<T> {
  const isAuthEntry = path === "/api/auth/login" || path === "/api/auth/register";
  const allowWakeRetry = !firstApiCallCompleted || isAuthEntry;
  if (!allowWakeRetry) {
    return rawRequestOnce<T>(path, init, timeoutMs);
  }

  const deadline = Date.now() + COLD_START_MAX_WAIT_MS;
  let releaseWake: (() => void) | null = null;
  const triggerWake = () => {
    if (!releaseWake) {
      releaseWake = setWakeSignal(true);
    }
  };
  const slowTimer = setTimeout(triggerWake, COLD_START_SLOW_MS);

  try {
    let attempt = 0;
    while (true) {
      const remaining = deadline - Date.now();
      const attemptTimeout = Math.max(1500, Math.min(timeoutMs, remaining));
      try {
        const res = await rawRequestOnce<T>(path, init, attemptTimeout);
        firstApiCallCompleted = true;
        return res;
      } catch (err) {
        const apiErr = err instanceof ApiError ? err : new ApiError(0, "NETWORK_ERROR", "Network error");
        const isRetryable = apiErr.status === 0 || apiErr.status >= 500;
        if (!isRetryable) {
          firstApiCallCompleted = true;
          throw apiErr;
        }
        const left = deadline - Date.now();
        if (left <= 1000) {
          throw apiErr;
        }
        triggerWake();
        const backoff = COLD_START_BACKOFF_MS[Math.min(attempt, COLD_START_BACKOFF_MS.length - 1)];
        const waitMs = Math.min(backoff, Math.max(250, left - 500));
        attempt += 1;
        await sleepMs(waitMs);
      }
    }
  } finally {
    clearTimeout(slowTimer);
    if (releaseWake) {
      (releaseWake as () => void)();
    }
  }
}

function mockRoleFromEmail(email: string): Role {
  if (email.includes("manager")) return "manager";
  if (email.includes("staff")) return "staff";
  return "owner";
}

function stripCosts<T>(obj: T, role: Role): T {
  if (role === "owner") return obj;
  const forbidden = new Set(["cost_per_unit", "order_value", "total_order_value", "food_cost", "waste_cost", "total_cost", "cost_impact"]);
  const walk = (v: unknown): unknown => {
    if (Array.isArray(v)) return v.map(walk);
    if (v && typeof v === "object") {
      const out: Record<string, unknown> = {};
      for (const [k, val] of Object.entries(v)) {
        if (!forbidden.has(k)) out[k] = walk(val);
      }
      return out;
    }
    return v;
  };
  return walk(obj) as T;
}

let mockRole: Role = "owner";

export const api = {
  async testHealth(baseUrl?: string): Promise<{ ok: boolean; status?: string; db?: string; url: string; error?: string }> {
    const target = (baseUrl ?? memBaseUrl).trim().replace(/\/+$/, "");
    if (!target) {
      return { ok: false, url: target, error: "Server URL is empty" };
    }
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 6000);
    try {
      const resp = await fetch(`${target}/api/health`, { signal: ctrl.signal });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        return { ok: false, url: target, error: `HTTP ${resp.status}` };
      }
      return { ok: true, status: data?.status || "ok", db: data?.db || "ok", url: target };
    } catch (err) {
      return {
        ok: false,
        url: target,
        error: err instanceof Error ? err.message : "Network error",
      };
    } finally {
      clearTimeout(timer);
    }
  },

  async register(name: string, email: string, password: string): Promise<{ token: string; user: User; restaurants: Restaurant[] }> {
    if (memUseMocks) {
      mockRole = "owner";
      return { token: "mock-owner-token", user: { id: 99, name, email, role: "owner", is_active: true }, restaurants: [] };
    }
    return request("/api/auth/register", { method: "POST", body: JSON.stringify({ name, email, password }) });
  },

  async login(email: string, password: string): Promise<{ token: string; user: User; restaurants: Restaurant[] }> {
    if (memUseMocks) {
      mockRole = mockRoleFromEmail(email);
      const bundle = MOCK_USERS_BY_ROLE[mockRole];
      return { token: `mock-${mockRole}-token`, user: bundle.user, restaurants: bundle.restaurants };
    }
    return request("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
  },

  async getMe(timeoutMs = 5000): Promise<{ user: User; restaurants: Restaurant[] }> {
    if (memUseMocks) {
      return MOCK_USERS_BY_ROLE[mockRole];
    }
    return request("/api/me", {}, timeoutMs);
  },

  async updateMe(payload: { name?: string; current_password?: string; new_password?: string }): Promise<{ user: User }> {
    if (memUseMocks) {
      const cur = MOCK_USERS_BY_ROLE[mockRole].user;
      return { user: { ...cur, name: payload.name || cur.name } };
    }
    return request("/api/me", { method: "PATCH", body: JSON.stringify(payload) });
  },

  async geocode(city: string): Promise<{ results: GeocodeCandidate[] }> {
    if (memUseMocks) return { results: MOCK_GEOCODE };
    return request(`/api/geocode?city=${encodeURIComponent(city)}`);
  },

  async listRestaurants(): Promise<{ restaurants: Restaurant[] }> {
    if (memUseMocks) return { restaurants: MOCK_RESTAURANTS };
    return request("/api/restaurants");
  },

  async createRestaurant(payload: Partial<Restaurant> & { name: string; city: string }): Promise<{ restaurant: Restaurant }> {
    if (memUseMocks) {
      return {
        restaurant: {
          id: Date.now(),
          owner_id: 1,
          name: payload.name,
          city: payload.city,
          country_code: payload.country_code || "IN",
          lat: payload.lat ?? 17.38405,
          lon: payload.lon ?? 78.45636,
          timezone: payload.timezone || "Asia/Kolkata",
        },
      };
    }
    return request("/api/restaurants", { method: "POST", body: JSON.stringify(payload) });
  },

  async updateRestaurant(rid: number, payload: Partial<Restaurant>): Promise<{ restaurant: Restaurant }> {
    if (memUseMocks) {
      const base = MOCK_RESTAURANTS.find((r) => r.id === rid) || MOCK_RESTAURANTS[0];
      return { restaurant: { ...base, ...payload } };
    }
    return request(`/api/restaurants/${rid}`, { method: "PUT", body: JSON.stringify(payload) });
  },

  async listItems(rid: number, includeInactive = false): Promise<{ items: Item[] }> {
    if (memUseMocks) return stripCosts({ items: MOCK_ITEMS }, mockRole);
    return request(`/api/restaurants/${rid}/items?include_inactive=${includeInactive}`);
  },

  async createItem(rid: number, payload: Omit<Item, "id" | "restaurant_id" | "is_active">): Promise<{ item: Item }> {
    if (memUseMocks) {
      return { item: { id: Date.now(), restaurant_id: rid, is_active: true, ...payload } };
    }
    return request(`/api/restaurants/${rid}/items`, { method: "POST", body: JSON.stringify(payload) });
  },

  async updateItem(rid: number, itemId: number, payload: Partial<Item>): Promise<{ item: Item }> {
    if (memUseMocks) {
      const base = MOCK_ITEMS.find((i) => i.id === itemId) || MOCK_ITEMS[0];
      return { item: { ...base, ...payload } };
    }
    return request(`/api/restaurants/${rid}/items/${itemId}`, { method: "PUT", body: JSON.stringify(payload) });
  },

  async listUsers(rid: number): Promise<{ users: User[] }> {
    if (memUseMocks) {
      const filtered = mockRole === "manager" ? MOCK_TEAM.filter((u) => u.role === "staff") : MOCK_TEAM;
      return { users: filtered };
    }
    return request(`/api/restaurants/${rid}/users`);
  },

  async createUser(rid: number, payload: { name: string; email: string; password: string; role: "manager" | "staff" }): Promise<{ user: User }> {
    if (memUseMocks) {
      return { user: { id: Date.now(), name: payload.name, email: payload.email, role: payload.role, restaurant_id: rid, is_active: true } };
    }
    return request(`/api/restaurants/${rid}/users`, { method: "POST", body: JSON.stringify(payload) });
  },

  async patchUser(uid: number, payload: { is_active?: boolean; password?: string }): Promise<{ user: User }> {
    if (memUseMocks) {
      const base = MOCK_TEAM.find((u) => u.id === uid) || MOCK_TEAM[0];
      return { user: { ...base, is_active: payload.is_active ?? base.is_active } };
    }
    return request(`/api/users/${uid}`, { method: "PATCH", body: JSON.stringify(payload) });
  },

  async listEntries(rid: number, params: { date?: string; from?: string; to?: string; item?: number } = {}): Promise<{ entries: DailyEntry[]; items_meta: ItemMeta[]; today?: string }> {
    if (memUseMocks) {
      return { entries: MOCK_ENTRIES, items_meta: params.date ? MOCK_ITEMS_META : [] };
    }
    const qs = new URLSearchParams();
    if (params.date) qs.set("date", params.date);
    if (params.from) qs.set("from", params.from);
    if (params.to) qs.set("to", params.to);
    if (params.item) qs.set("item", String(params.item));
    const q = qs.toString();
    return request(`/api/restaurants/${rid}/entries${q ? `?${q}` : ""}`);
  },

  async saveEntries(
    rid: number,
    entryDate: string,
    entries: Array<{
      item_id: number;
      opening: number;
      delivered: number;
      closing: number;
      wasted: number;
      opening_source?: "manual" | "scale";
      opening_reading_id?: number | null;
      closing_source?: "manual" | "scale";
      closing_reading_id?: number | null;
    }>
  ): Promise<{ entries: DailyEntry[]; warnings: Array<{ item_id: number; code: string; message: string }> }> {
    if (memUseMocks) {
      const saved: DailyEntry[] = entries.map((e, idx) => ({
        id: 2000 + idx,
        restaurant_id: rid,
        item_id: e.item_id,
        item_name: MOCK_ITEMS_META.find((m) => m.item_id === e.item_id)?.name || `Item ${e.item_id}`,
        unit: MOCK_ITEMS_META.find((m) => m.item_id === e.item_id)?.unit || "kg",
        entry_date: entryDate,
        opening: e.opening,
        delivered: e.delivered,
        closing: e.closing,
        wasted: e.wasted,
        consumption: Number((e.opening + e.delivered - e.closing - e.wasted).toFixed(2)),
        status: "submitted",
        entered_by: MOCK_USERS_BY_ROLE[mockRole].user.id,
        entered_by_role: mockRole,
      }));
      return { entries: saved, warnings: [] };
    }
    return request(`/api/restaurants/${rid}/entries`, {
      method: "POST",
      body: JSON.stringify({ entry_date: entryDate, entries }),
    });
  },

  async updateEntry(eid: number, payload: { opening?: number; delivered?: number; closing?: number; wasted?: number; reason?: string }): Promise<{ entry: DailyEntry; warnings: Array<{ item_id: number; code: string; message: string }> }> {
    if (memUseMocks) {
      const base = MOCK_ENTRIES.find((e) => e.id === eid) || MOCK_ENTRIES[0];
      const opening = payload.opening ?? base.opening;
      const delivered = payload.delivered ?? base.delivered;
      const closing = payload.closing ?? base.closing;
      const wasted = payload.wasted ?? base.wasted;
      return {
        entry: { ...base, opening, delivered, closing, wasted, consumption: Number((opening + delivered - closing - wasted).toFixed(2)) },
        warnings: [],
      };
    }
    return request(`/api/entries/${eid}`, { method: "PUT", body: JSON.stringify(payload) });
  },

  async approveEntries(rid: number, payload: { date?: string; entry_ids?: number[] }): Promise<{ approved_count: number; entry_ids: number[] }> {
    if (memUseMocks) return { approved_count: payload.entry_ids?.length || 2, entry_ids: payload.entry_ids || [1601, 1602] };
    return request(`/api/restaurants/${rid}/entries/approve`, { method: "POST", body: JSON.stringify(payload) });
  },

  async getPredictions(rid: number, date?: string): Promise<PredictionsResponse> {
    if (memUseMocks) return MOCK_PREDICTIONS;
    return request(`/api/restaurants/${rid}/predictions${date ? `?date=${encodeURIComponent(date)}` : ""}`);
  },

  async getOrders(rid: number, date?: string): Promise<OrdersResponse> {
    if (memUseMocks) return stripCosts(MOCK_ORDERS, mockRole);
    return request(`/api/restaurants/${rid}/orders${date ? `?date=${encodeURIComponent(date)}` : ""}`);
  },

  async getInsights(rid: number, date?: string): Promise<InsightsResponse> {
    if (memUseMocks) return MOCK_INSIGHTS;
    return request(`/api/restaurants/${rid}/insights${date ? `?date=${encodeURIComponent(date)}` : ""}`);
  },

  async getReportSummary(rid: number, from?: string, to?: string): Promise<ReportSummaryResponse> {
    if (memUseMocks) return stripCosts(MOCK_REPORT_SUMMARY, mockRole);
    const qs = new URLSearchParams();
    if (from) qs.set("from", from);
    if (to) qs.set("to", to);
    const q = qs.toString();
    return request(`/api/restaurants/${rid}/reports/summary${q ? `?${q}` : ""}`);
  },

  async getAudit(rid: number): Promise<{ logs: AuditLogItem[] }> {
    if (memUseMocks) return { logs: MOCK_AUDIT };
    return request(`/api/restaurants/${rid}/audit`);
  },

  async getEvaluation(): Promise<EvaluationResponse> {
    if (memUseMocks) return MOCK_EVALUATION;
    return request("/api/evaluation");
  },

  async downloadImportTemplate(rid: number): Promise<void> {
    if (memUseMocks) return;
    const headers: Record<string, string> = {};
    if (memToken) headers.Authorization = `Bearer ${memToken}`;
    const resp = await fetch(`${memBaseUrl}/api/restaurants/${rid}/imports/template`, { headers });
    if (!resp.ok) throw new ApiError(resp.status, "HTTP_ERROR", `Template download failed (${resp.status})`);
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `smartstock_template_rid_${rid}.xlsx`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  async uploadImportSheet(rid: number, file: File): Promise<ImportPreviewResponse> {
    const form = new FormData();
    form.append("file", file);
    const headers: Record<string, string> = {};
    if (memToken) headers.Authorization = `Bearer ${memToken}`;
    const resp = await fetch(`${memBaseUrl}/api/restaurants/${rid}/imports`, {
      method: "POST",
      headers,
      body: form,
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      const err = data?.error || {};
      throw new ApiError(resp.status, err.code || "HTTP_ERROR", err.message || `Upload failed (${resp.status})`, err.details || {});
    }
    return data as ImportPreviewResponse;
  },

  async commitImportSheet(rid: number, importId: number, rows: ImportRowPreview[]): Promise<ImportCommitResponse> {
    return request(`/api/restaurants/${rid}/imports/${importId}/commit`, {
      method: "POST",
      body: JSON.stringify({ rows }),
    });
  },

  async getPrepPlan(rid: number, date?: string): Promise<PrepPlanResponse> {
    return request(`/api/restaurants/${rid}/prep-plan${date ? `?date=${encodeURIComponent(date)}` : ""}`);
  },

  async getAlerts(rid: number, date?: string): Promise<AlertsResponse> {
    const res = await request<AlertsResponse>(
      `/api/restaurants/${rid}/alerts${date ? `?date=${encodeURIComponent(date)}` : ""}`,
    );
    return memUseMocks ? stripCosts(res, mockRole) : res;
  },

  async dismissAlert(rid: number, key: string, date?: string): Promise<{ dismissed: boolean; alert_key: string; date: string }> {
    return request(`/api/restaurants/${rid}/alerts/${encodeURIComponent(key)}/dismiss${date ? `?date=${encodeURIComponent(date)}` : ""}`, {
      method: "POST",
    });
  },

  async listSuppliers(rid: number, includeInactive = false): Promise<{ suppliers: Supplier[] }> {
    return request(`/api/restaurants/${rid}/suppliers?include_inactive=${includeInactive}`);
  },

  async createSupplier(rid: number, payload: { name: string; phone?: string; whatsapp_phone?: string; notes?: string }): Promise<{ supplier: Supplier }> {
    return request(`/api/restaurants/${rid}/suppliers`, { method: "POST", body: JSON.stringify(payload) });
  },

  async updateSupplier(rid: number, sid: number, payload: Partial<Supplier>): Promise<{ supplier: Supplier }> {
    return request(`/api/restaurants/${rid}/suppliers/${sid}`, { method: "PUT", body: JSON.stringify(payload) });
  },

  async getOrderMessages(rid: number, date?: string): Promise<OrderMessagesResponse> {
    return request(`/api/restaurants/${rid}/orders/messages${date ? `?date=${encodeURIComponent(date)}` : ""}`);
  },

  async listPurchaseOrders(rid: number): Promise<{ purchase_orders: PurchaseOrderRecord[] }> {
    return request(`/api/restaurants/${rid}/purchase-orders`);
  },

  async createPurchaseOrder(
    rid: number,
    payload: {
      supplier_id: number | null;
      for_date: string;
      channel: "whatsapp" | "sms" | "copy";
      lines: Array<{ item_id: number; item_name?: string; unit?: string; qty: number }>;
      idempotency_key?: string;
    },
  ): Promise<{ purchase_order: PurchaseOrderRecord; deduplicated?: boolean }> {
    return request(`/api/restaurants/${rid}/purchase-orders`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  async getWeeklyReport(rid: number, weekStart?: string): Promise<WeeklyReportResponse> {
    return request(
      `/api/restaurants/${rid}/reports/weekly${weekStart ? `?week_start=${encodeURIComponent(weekStart)}` : ""}`,
    );
  },

  async downloadWeeklyReportPdf(rid: number, weekStart?: string): Promise<void> {
    const qs = new URLSearchParams({ format: "pdf" });
    if (weekStart) qs.set("week_start", weekStart);
    const headers: Record<string, string> = {};
    if (memToken) headers.Authorization = `Bearer ${memToken}`;
    const resp = await fetch(`${memBaseUrl}/api/restaurants/${rid}/reports/weekly?${qs.toString()}`, { headers });
    if (!resp.ok) throw new ApiError(resp.status, "HTTP_ERROR", `PDF download failed (${resp.status})`);
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `smartstock_weekly_${rid}_${weekStart || "latest"}.pdf`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  async emailWeeklyReport(rid: number, weekStart?: string): Promise<{ sent: boolean; to: string }> {
    return request(
      `/api/restaurants/${rid}/reports/weekly/email${weekStart ? `?week_start=${encodeURIComponent(weekStart)}` : ""}`,
      { method: "POST" },
    );
  },

  async listDevices(rid: number): Promise<{ devices: Device[]; public_device_url?: string; offline_minutes?: number }> {
    return request(`/api/restaurants/${rid}/devices`);
  },

  async createDevice(
    rid: number,
    payload: { device_code: string; name: string },
  ): Promise<{ device: Device; token: string; public_device_url?: string; secrets_h?: string }> {
    return request(`/api/restaurants/${rid}/devices`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  async patchDevice(rid: number, did: number, payload: { name?: string; is_active?: boolean }): Promise<{ device: Device }> {
    return request(`/api/restaurants/${rid}/devices/${did}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  async rotateDeviceToken(
    rid: number,
    did: number,
  ): Promise<{ device: Device; token: string; public_device_url?: string; secrets_h?: string }> {
    return request(`/api/restaurants/${rid}/devices/${did}/rotate-token`, {
      method: "POST",
    });
  },

  async listScaleReadings(
    rid: number,
    params: { date?: string; status?: "pending" | "used" | "dismissed" } = {},
  ): Promise<{ readings: ScaleReading[] }> {
    const qs = new URLSearchParams();
    if (params.date) qs.set("date", params.date);
    if (params.status) qs.set("status", params.status);
    const q = qs.toString();
    return request(`/api/restaurants/${rid}/scale-readings${q ? `?${q}` : ""}`);
  },

  async dismissScaleReading(rid: number, readingId: number): Promise<{ reading: ScaleReading }> {
    return request(`/api/restaurants/${rid}/scale-readings/${readingId}/dismiss`, {
      method: "POST",
    });
  },
};
