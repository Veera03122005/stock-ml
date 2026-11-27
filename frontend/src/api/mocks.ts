import type {
  AuditLogItem,
  DailyEntry,
  EvaluationResponse,
  GeocodeCandidate,
  InsightsResponse,
  Item,
  ItemMeta,
  OrdersResponse,
  PredictionsResponse,
  ReportSummaryResponse,
  Restaurant,
  Role,
  User,
} from "../types";

export const MOCK_RESTAURANTS: Restaurant[] = [
  {
    id: 1,
    owner_id: 1,
    name: "Demo Non-Veg Kitchen",
    city: "Hyderabad",
    country_code: "IN",
    lat: 17.38405,
    lon: 78.45636,
    timezone: "Asia/Kolkata",
    created_at: "2026-11-27T14:00:00Z",
  },
  {
    id: 2,
    owner_id: 1,
    name: "Banjara Hills Express",
    city: "Hyderabad",
    country_code: "IN",
    lat: 17.4156,
    lon: 78.4347,
    timezone: "Asia/Kolkata",
    created_at: "2026-11-27T15:00:00Z",
  },
];

export const MOCK_USERS_BY_ROLE: Record<Role, { user: User; restaurants: Restaurant[] }> = {
  owner: {
    user: {
      id: 1,
      name: "Demo Owner",
      email: "demo.owner@smartstock.app",
      role: "owner",
      is_active: true,
    },
    restaurants: MOCK_RESTAURANTS,
  },
  manager: {
    user: {
      id: 2,
      name: "Demo Manager",
      email: "demo.manager@smartstock.app",
      role: "manager",
      restaurant_id: 1,
      is_active: true,
    },
    restaurants: [MOCK_RESTAURANTS[0]],
  },
  staff: {
    user: {
      id: 3,
      name: "Demo Staff 1",
      email: "demo.staff1@smartstock.app",
      role: "staff",
      restaurant_id: 1,
      is_active: true,
    },
    restaurants: [MOCK_RESTAURANTS[0]],
  },
};

export const MOCK_GEOCODE: GeocodeCandidate[] = [
  { name: "Hyderabad", country_code: "IN", admin1: "Telangana", lat: 17.38405, lon: 78.45636, timezone: "Asia/Kolkata" },
  { name: "Hyderabad", country_code: "PK", admin1: "Sindh", lat: 25.39242, lon: 68.37366, timezone: "Asia/Karachi" },
];

export const MOCK_ITEMS: Item[] = [
  { id: 1, restaurant_id: 1, name: "Chicken", unit: "kg", shelf_life_days: 1, delivery_gap_days: 1, cost_per_unit: 240, is_active: true },
  { id: 2, restaurant_id: 1, name: "Mutton", unit: "kg", shelf_life_days: 1, delivery_gap_days: 1, cost_per_unit: 700, is_active: true },
  { id: 3, restaurant_id: 1, name: "Fish", unit: "kg", shelf_life_days: 1, delivery_gap_days: 1, cost_per_unit: 380, is_active: true },
  { id: 4, restaurant_id: 1, name: "Eggs", unit: "pcs", shelf_life_days: 7, delivery_gap_days: 3, cost_per_unit: 7, is_active: true },
  { id: 5, restaurant_id: 1, name: "Rice", unit: "kg", shelf_life_days: 180, delivery_gap_days: 7, cost_per_unit: 68, is_active: true },
  { id: 6, restaurant_id: 1, name: "Cooking oil", unit: "L", shelf_life_days: 90, delivery_gap_days: 7, cost_per_unit: 145, is_active: true },
  { id: 7, restaurant_id: 1, name: "Onion", unit: "kg", shelf_life_days: 14, delivery_gap_days: 3, cost_per_unit: 42, is_active: true },
  { id: 8, restaurant_id: 1, name: "Tomato", unit: "kg", shelf_life_days: 5, delivery_gap_days: 2, cost_per_unit: 38, is_active: true },
];

export const MOCK_TEAM: User[] = [
  { id: 2, name: "Demo Manager", email: "demo.manager@smartstock.app", role: "manager", restaurant_id: 1, is_active: true },
  { id: 3, name: "Demo Staff 1", email: "demo.staff1@smartstock.app", role: "staff", restaurant_id: 1, is_active: true },
  { id: 4, name: "Demo Staff 2", email: "demo.staff2@smartstock.app", role: "staff", restaurant_id: 1, is_active: true },
];

export const MOCK_ITEMS_META: ItemMeta[] = [
  { item_id: 1, name: "Chicken", unit: "kg", shelf_life_days: 1, delivery_gap_days: 1, yesterday_closing: 4.5 },
  { item_id: 2, name: "Mutton", unit: "kg", shelf_life_days: 1, delivery_gap_days: 1, yesterday_closing: 2.0 },
  { item_id: 3, name: "Fish", unit: "kg", shelf_life_days: 1, delivery_gap_days: 1, yesterday_closing: 1.5 },
  { item_id: 4, name: "Eggs", unit: "pcs", shelf_life_days: 7, delivery_gap_days: 3, yesterday_closing: 60 },
];

export const MOCK_ENTRIES: DailyEntry[] = [
  {
    id: 1601,
    restaurant_id: 1,
    item_id: 1,
    item_name: "Chicken",
    unit: "kg",
    entry_date: new Date().toISOString().slice(0, 10),
    opening: 4.5,
    delivered: 40,
    closing: 3.0,
    wasted: 1.5,
    consumption: 40.0,
    status: "submitted",
    entered_by: 3,
    entered_by_role: "staff",
  },
  {
    id: 1602,
    restaurant_id: 1,
    item_id: 2,
    item_name: "Mutton",
    unit: "kg",
    entry_date: new Date().toISOString().slice(0, 10),
    opening: 2.0,
    delivered: 16,
    closing: 1.5,
    wasted: 0.5,
    consumption: 16.0,
    status: "submitted",
    entered_by: 3,
    entered_by_role: "staff",
  },
];

export const MOCK_PREDICTIONS: PredictionsResponse = {
  restaurant_id: 1,
  target_date: "2026-11-28",
  has_pending_today: true,
  weather: { temp_max: 29.4, precipitation: 2.1, heavy_rain: false },
  holiday: { is_holiday: false, name: null, type: "none", verified: true, days_to_next_holiday: 8 },
  predictions: [
    {
      item_id: 1,
      item_name: "Chicken",
      unit: "kg",
      shelf_life_days: 1,
      approved_days: 197,
      model: "xgb_pooled",
      predicted_consumption: 38.5,
      predicted_waste: 1.4,
      prep_less_qty: 1.4,
      prep_less_text: "Prep about 1.4 kg less Chicken tomorrow",
      message: null,
    },
    {
      item_id: 2,
      item_name: "Mutton",
      unit: "kg",
      shelf_life_days: 1,
      approved_days: 197,
      model: "xgb_pooled",
      predicted_consumption: 15.2,
      predicted_waste: 0.6,
      prep_less_qty: 0.6,
      prep_less_text: "Prep about 0.6 kg less Mutton tomorrow",
      message: null,
    },
    {
      item_id: 9,
      item_name: "New Spice",
      unit: "kg",
      shelf_life_days: 30,
      approved_days: 2,
      model: "none",
      predicted_consumption: null,
      predicted_waste: null,
      prep_less_qty: null,
      prep_less_text: null,
      message: "Not enough data yet",
    },
  ],
};

export const MOCK_ORDERS: OrdersResponse = {
  restaurant_id: 1,
  for_date: "2026-11-28",
  has_pending_today: true,
  total_order_value: 21400,
  orders: [
    {
      item_id: 1,
      item_name: "Chicken",
      unit: "kg",
      order_qty: 42.5,
      cover_days: 1,
      need: 39.9,
      safety: 2.6,
      usable_stock: 0,
      reason: "Covers 1 day · Saturday uplift · 2.6 kg buffer · 0 usable leftover",
      reasons: ["Covers 1 day", "Saturday uplift", "2.6 kg buffer", "0 usable leftover"],
      cost_per_unit: 240,
      order_value: 10200,
    },
    {
      item_id: 2,
      item_name: "Mutton",
      unit: "kg",
      order_qty: 16.0,
      cover_days: 1,
      need: 15.8,
      safety: 1.2,
      usable_stock: 0,
      reason: "Covers 1 day · Saturday uplift · 1.2 kg buffer · 0 usable leftover",
      reasons: ["Covers 1 day", "Saturday uplift", "1.2 kg buffer", "0 usable leftover"],
      cost_per_unit: 700,
      order_value: 11200,
    },
  ],
};

export const MOCK_INSIGHTS: InsightsResponse = {
  restaurant_id: 1,
  for_date: "2026-11-28",
  label: "AI advice (Gemini) — based on SmartStock's predictions",
  source: "gemini",
  text: "- Order 42.5 kg Chicken and 16.0 kg Mutton for 1-day cover.\n- Prep about 1.4 kg less Chicken tomorrow to reduce perishable waste.\n- Mild weather (29.4 C) keeps weekend demand steady.\n- Review closing counts before evening prep.",
  bullets: [
    "Order 42.5 kg Chicken and 16.0 kg Mutton for 1-day cover.",
    "Prep about 1.4 kg less Chicken tomorrow to reduce perishable waste.",
    "Mild weather (29.4 C) keeps weekend demand steady.",
    "Review closing counts before evening prep.",
  ],
};

export const MOCK_REPORT_SUMMARY: ReportSummaryResponse = {
  restaurant_id: 1,
  from: "2026-11-01",
  to: "2026-11-16",
  pending_approvals_count: 16,
  totals: {
    consumption_qty: 1240.5,
    waste_qty: 48.0,
    food_cost: 185400,
    waste_cost: 7250,
  },
  by_item: [
    { item_id: 1, item_name: "Chicken", unit: "kg", consumption_qty: 560, waste_qty: 22.5, food_cost: 134400, waste_cost: 5400 },
    { item_id: 2, item_name: "Mutton", unit: "kg", consumption_qty: 210, waste_qty: 8.0, food_cost: 147000, waste_cost: 5600 },
  ],
  daily_trend: [
    { date: "2026-11-12", consumption_qty: 76.0, waste_qty: 2.8, food_cost: 11200, waste_cost: 420 },
    { date: "2026-11-13", consumption_qty: 80.5, waste_qty: 3.1, food_cost: 12100, waste_cost: 470 },
    { date: "2026-11-14", consumption_qty: 92.0, waste_qty: 3.5, food_cost: 13800, waste_cost: 510 },
    { date: "2026-11-15", consumption_qty: 98.5, waste_qty: 4.0, food_cost: 14900, waste_cost: 600 },
    { date: "2026-11-16", consumption_qty: 79.0, waste_qty: 2.5, food_cost: 11900, waste_cost: 380 },
  ],
};

export const MOCK_AUDIT: AuditLogItem[] = [
  {
    id: 12,
    user_id: 2,
    restaurant_id: 1,
    action: "entry_corrected",
    entity: "daily_entries",
    entity_id: 1609,
    detail: { field: "closing", old_value: 4.0, new_value: 4.5, reason: "Recounted cold storage crate" },
    at: "2026-11-17T19:05:00Z",
  },
];

export const MOCK_EVALUATION: EvaluationResponse = {
  disclaimer: "The demo restaurant's 200-day history is synthetic. Weather and holidays are real.",
  tables: {
    forecast_metrics: [],
    waste_metrics: [],
    cold_start: [],
    order_simulation: [],
  },
  charts: [],
  results_markdown: "Evaluation artifacts will populate once Agent A runs `make results`.",
};
