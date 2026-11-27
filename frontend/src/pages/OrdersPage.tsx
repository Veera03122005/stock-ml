import React, { useEffect, useState } from "react";
import { ShoppingCart, Sparkles } from "lucide-react";
import { api, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { InsightsResponse, OrdersResponse } from "../types";

function tomorrowIso() {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  return d.toISOString().slice(0, 10);
}

export function OrdersPage() {
  const { selectedRid, user } = useAuth();
  const [forDate, setForDate] = useState(tomorrowIso);
  const [ordersData, setOrdersData] = useState<OrdersResponse | null>(null);
  const [insights, setInsights] = useState<InsightsResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedRid) return;
    setErr(null);
    Promise.all([api.getOrders(selectedRid, forDate), api.getInsights(selectedRid, forDate)])
      .then(([o, ins]) => {
        setOrdersData(o);
        setInsights(ins);
      })
      .catch((e) => setErr(e instanceof ApiError ? e.message : "Failed to load order list."));
  }, [selectedRid, forDate]);

  const isOwner = user?.role === "owner";

  return (
    <div className="space-y-3.5">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-bold text-slate-900">Suggested Order List</h1>
          <p className="text-xs text-slate-500">Safety-buffered quantities per delivery gap.</p>
        </div>
        <input
          type="date"
          value={forDate}
          onChange={(e) => setForDate(e.target.value)}
          className="rounded-xl border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
        />
      </div>

      {err && <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-3">{err}</div>}

      {/* Gemini Advice Card */}
      {insights && (
        <div className="bg-gradient-to-br from-emerald-50 to-teal-50 border border-emerald-200 rounded-2xl p-3.5 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-xs font-bold text-emerald-900">
              <Sparkles className="w-4 h-4 text-emerald-600 shrink-0" />
              <span>{insights.label}</span>
            </div>
            <span className="text-[10px] font-semibold uppercase px-2 py-0.5 rounded-full bg-white text-emerald-700 border border-emerald-200">
              {insights.source}
            </span>
          </div>
          <ul className="space-y-1.5 text-xs text-slate-800 list-disc pl-4">
            {insights.bullets.map((b, i) => (
              <li key={i}>{b}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Owner-only Total Order Value */}
      {isOwner && ordersData && ordersData.total_order_value !== undefined && (
        <div className="bg-slate-900 text-white rounded-2xl p-3.5 flex items-center justify-between">
          <div className="text-xs text-slate-300">Estimated Total Order Value</div>
          <div className="text-lg font-bold">₹{ordersData.total_order_value.toLocaleString()}</div>
        </div>
      )}

      {ordersData && (
        <div className="space-y-2.5">
          {ordersData.orders.map((o) => (
            <div key={o.item_id} className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <ShoppingCart className="w-4 h-4 text-emerald-600 shrink-0" />
                  <span className="font-semibold text-sm text-slate-900">{o.item_name}</span>
                </div>
                <span className="text-base font-bold text-emerald-700">
                  {o.order_qty} {o.unit}
                </span>
              </div>
              <div className="text-xs text-slate-600">{o.reason}</div>
              {isOwner && o.order_value !== undefined && (
                <div className="pt-1 border-t border-slate-100 flex items-center justify-between text-xs text-slate-700">
                  <span>Unit cost: ₹{o.cost_per_unit}</span>
                  <span className="font-semibold">Line value: ₹{o.order_value.toLocaleString()}</span>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
