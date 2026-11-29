export type Role = "owner" | "manager" | "staff";

export interface User {
  id: number;
  name: string;
  email: string;
  role: Role;
  restaurant_id?: number;
  is_active: boolean;
  created_at?: string;
}

export interface Restaurant {
  id: number;
  owner_id: number;
  name: string;
  city: string;
  country_code: string;
  lat: number;
  lon: number;
  timezone: string;
  entry_mode?: "manual" | "sensor";
  created_at?: string;
}

export interface Device {
  id: number;
  restaurant_id: number;
  device_code: string;
  name: string;
  is_active: boolean;
  online: boolean;
  last_seen_at: string | null;
  fw_version: string | null;
  rssi: number | null;
  ip: string | null;
  queued_count: number;
  created_at: string | null;
}

export interface ScaleReading {
  id: number;
  restaurant_id: number;
  device_id: number;
  device_code: string | null;
  item_id: number;
  item_name: string | null;
  unit: string | null;
  field: "opening" | "closing";
  weight_g: number;
  weight_kg: number;
  stable: boolean;
  client_reading_id: string;
  measured_at: string | null;
  received_at: string | null;
  entry_date: string;
  status: "pending" | "used" | "dismissed";
  used_entry_id: number | null;
  used_by: number | null;
  used_at: string | null;
}

export interface GeocodeCandidate {
  name: string;
  country_code: string;
  admin1: string;
  lat: number;
  lon: number;
  timezone: string;
}

export interface Item {
  id: number;
  restaurant_id: number;
  name: string;
  unit: "kg" | "L" | "pcs";
  shelf_life_days: number;
  delivery_gap_days: number;
  cost_per_unit?: number;
  supplier_id?: number | null;
  supplier_name?: string | null;
  is_active: boolean;
}

export interface DailyEntry {
  id: number;
  restaurant_id: number;
  item_id: number;
  item_name?: string;
  unit?: string;
  entry_date: string;
  opening: number;
  delivered: number;
  closing: number;
  wasted: number;
  consumption: number;
  status: "submitted" | "approved";
  opening_source?: "manual" | "scale";
  closing_source?: "manual" | "scale";
  opening_reading_id?: number | null;
  closing_reading_id?: number | null;
  entered_by: number;
  entered_by_role: Role;
  approved_by?: number | null;
  approved_at?: string | null;
}

export interface ItemMeta {
  item_id: number;
  name: string;
  unit: "kg" | "L" | "pcs";
  shelf_life_days: number;
  delivery_gap_days: number;
  yesterday_closing: number | null;
}

export interface EntryWarning {
  item_id: number;
  code: string;
  message: string;
}

export interface PredictionItem {
  item_id: number;
  item_name: string;
  unit: string;
  shelf_life_days: number;
  approved_days: number;
  model: "xgb_pooled" | "ma7" | "none";
  predicted_consumption: number | null;
  predicted_waste: number | null;
  prep_less_qty: number | null;
  prep_less_text: string | null;
  message: string | null;
}

export interface PredictionsResponse {
  restaurant_id: number;
  target_date: string;
  has_pending_today: boolean;
  weather: {
    temp_max: number | null;
    precipitation: number | null;
    heavy_rain: boolean;
  };
  holiday: {
    is_holiday: boolean;
    name: string | null;
    type: string;
    verified: boolean;
    days_to_next_holiday: number | null;
  };
  predictions: PredictionItem[];
}

export interface OrderLine {
  item_id: number;
  item_name: string;
  unit: string;
  order_qty: number;
  cover_days: number;
  need: number;
  safety: number;
  usable_stock: number;
  reason: string;
  reasons: string[];
  cost_per_unit?: number;
  order_value?: number;
  pending_approval?: boolean;
}

export interface OrdersResponse {
  restaurant_id: number;
  for_date: string;
  has_pending_today: boolean;
  total_order_value?: number;
  orders: OrderLine[];
}

export interface InsightsResponse {
  restaurant_id: number;
  for_date: string;
  label: string;
  source: "gemini" | "template";
  text: string;
  bullets: string[];
}

export interface ReportSummaryResponse {
  restaurant_id: number;
  from: string;
  to: string;
  pending_approvals_count: number;
  totals: {
    consumption_qty: number;
    waste_qty: number;
    food_cost?: number;
    waste_cost?: number;
    waste_pct_of_food_cost?: number;
  };
  by_item: Array<{
    item_id: number;
    item_name: string;
    unit: string;
    consumption_qty: number;
    waste_qty: number;
    food_cost?: number;
    waste_cost?: number;
  }>;
  daily_trend: Array<{
    date: string;
    consumption_qty: number;
    waste_qty: number;
    food_cost?: number;
    waste_cost?: number;
  }>;
  sensor?: {
    devices_total: number;
    devices_online: number;
    readings_today: number;
    scale_coverage_pct: number;
    devices: Array<{
      id: number;
      device_code: string;
      name: string;
      is_active: boolean;
      online: boolean;
      last_seen_at: string | null;
    }>;
  };
}

export interface AuditLogItem {
  id: number;
  user_id: number | null;
  user_name?: string | null;
  restaurant_id: number | null;
  action: string;
  label?: string;
  entity: string;
  entity_id: number | null;
  detail: Record<string, unknown>;
  at: string;
}

export interface EvaluationResponse {
  disclaimer: string;
  tables: {
    forecast_metrics: Array<Record<string, string | number>>;
    waste_metrics: Array<Record<string, string | number>>;
    cold_start: Array<Record<string, string | number>>;
    order_simulation: Array<Record<string, string | number>>;
  };
  charts: Array<{ name: string; title: string; url: string }>;
  results_markdown: string;
}

export interface ImportRowPreview {
  row_index: number;
  date: string;
  raw_item: string;
  item_id: number | null;
  matched_item_name: string | null;
  match_score: number;
  unit: string | null;
  opening: number | null;
  delivered: number;
  closing: number | null;
  wasted: number;
  consumption: number | null;
  ai_extracted: boolean;
  errors: string[];
  warnings: string[];
}

export interface ImportItemOption {
  id: number;
  name: string;
  unit: "kg" | "L" | "pcs";
}

export interface ImportPreviewResponse {
  import: {
    id: number;
    restaurant_id: number;
    filename: string;
    file_type: string;
    status: string;
    created_at: string | null;
    rows: ImportRowPreview[];
    summary: {
      total: number;
      valid: number;
      with_errors: number;
    };
    items?: ImportItemOption[];
  };
  items?: ImportItemOption[];
}

export interface ImportCommitResponse {
  import_id: number;
  status: string;
  saved_count: number;
  skipped_count: number;
  skipped: Array<{ row_index: number; error: string }>;
  warnings: Array<{ row_index?: number; item_id: number; code: string; message: string }>;
}

export interface PrepPlanItem {
  item_id: number;
  item_name: string;
  unit: string;
  shelf_life_days: number;
  model: string;
  forecast_today: number | null;
  waste_adjust: number | null;
  prep_qty: number | null;
  usable_stock: number;
  shortfall: number | null;
  delivery_not_entered?: boolean;
  shortfall_message?: string | null;
  reason: string;
  message: string | null;
}

export interface PrepPlanResponse {
  restaurant_id: number;
  date: string;
  weather: { temp_max: number | null; precipitation: number | null; heavy_rain: boolean };
  holiday: { is_holiday: boolean; name: string | null; type: string; verified: boolean; days_to_next_holiday: number | null };
  items: PrepPlanItem[];
}

export interface AlertItem {
  key: string;
  type: string;
  severity: "high" | "medium" | "low";
  item_id: number | null;
  title: string;
  detail: string;
  action_hint: string;
  target_route: string;
  cost_impact?: number;
}

export interface AlertsResponse {
  restaurant_id: number;
  date: string;
  count: number;
  alerts: AlertItem[];
}

export interface Supplier {
  id: number;
  restaurant_id: number;
  name: string;
  phone: string | null;
  whatsapp_phone: string | null;
  notes: string | null;
  is_active: boolean;
}

export interface OrderMessageGroup {
  supplier_id: number | null;
  supplier_name: string;
  phone: string | null;
  whatsapp_phone: string | null;
  lines: Array<{
    item_id: number;
    item_name: string;
    unit: string;
    order_qty: number;
  }>;
  message: string;
}

export interface OrderMessagesResponse {
  restaurant_id: number;
  for_date: string;
  groups: OrderMessageGroup[];
}

export interface PurchaseOrderRecord {
  id: number;
  restaurant_id: number;
  supplier_id: number | null;
  supplier_name: string;
  for_date: string;
  channel: "whatsapp" | "sms" | "copy";
  lines: Array<{ item_id: number; item_name: string; unit: string; qty: number }>;
  sent_by: number;
  sent_by_name: string | null;
  sent_at: string | null;
}

export interface WeeklyReportResponse {
  restaurant_id: number;
  restaurant_name: string;
  week_start: string;
  week_end: string;
  prev_week_start: string;
  prev_week_end: string;
  summary: {
    food_cost: number;
    waste_cost: number;
    waste_pct_of_food_cost: number;
  };
  consumption_by_item: Array<{
    item_id: number;
    item_name: string;
    unit: string;
    qty: number;
    prev_qty: number;
    pct_change: number | null;
  }>;
  waste_by_item: Array<{
    item_id: number;
    item_name: string;
    unit: string;
    qty: number;
    waste_cost: number;
  }>;
  top_wasted_items: Array<{
    item_id: number;
    item_name: string;
    unit: string;
    qty: number;
    waste_cost: number;
  }>;
  stockout_signals: Array<{
    item_id: number;
    item_name: string;
    zero_closing_days: number;
  }>;
  forecast_accuracy: {
    label: string;
    items: Array<{
      item_id: number;
      item_name: string;
      unit: string;
      days: number;
      wape: number | null;
    }>;
  };
  data_discipline: {
    missing_entry_days: number;
    late_approvals: number;
    corrections_made: number;
  };
  orders_sent: Array<{ supplier_name: string; count: number }>;
  email_enabled: boolean;
}
