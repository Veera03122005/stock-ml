import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { FileText } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, ApiError } from "../api/client";
import { TodayPrepCard } from "../components/TodayPrepCard";
import { useAuth } from "../context/AuthContext";
import type { AuditLogItem, DailyEntry, ReportSummaryResponse } from "../types";

export function OverviewPage() {
  const { selectedRid, selectedRestaurant } = useAuth();
  const [summary, setSummary] = useState<ReportSummaryResponse | null>(null);
  const [entries, setEntries] = useState<DailyEntry[]>([]);
  const [audit, setAudit] = useState<AuditLogItem[]>([]);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedRid) return;
    setErr(null);
    Promise.all([
      api.getReportSummary(selectedRid),
      api.listEntries(selectedRid),
      api.getAudit(selectedRid),
    ])
      .then(([rep, ent, aud]) => {
        setSummary(rep);
        setEntries(ent.entries.slice(0, 15));
        setAudit(aud.logs.slice(0, 10));
      })
      .catch((e) => setErr(e instanceof ApiError ? e.message : "Failed to load overview."));
  }, [selectedRid]);

  if (!selectedRid) {
    return (
      <div className="bg-white border border-slate-200 rounded-2xl p-4 text-xs text-slate-600">
        No restaurant selected. Go to Restaurants to create your first restaurant.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-bold text-slate-900">Restaurant Overview</h1>
          <p className="text-xs text-slate-500">
            {selectedRestaurant?.name} · {summary ? `${summary.from} → ${summary.to}` : "Last 30 days"}
          </p>
        </div>
        <Link
          to="/reports/weekly"
          className="inline-flex items-center gap-1 rounded-xl border border-emerald-300 bg-emerald-50 px-2.5 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-100 shrink-0"
        >
          <FileText className="w-3.5 h-3.5" />
          Weekly PDF
        </Link>
      </div>

      {err && <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-3">{err}</div>}

      <TodayPrepCard rid={selectedRid} />

      {summary && (
        <>
          <div className="grid grid-cols-2 gap-2.5">
            {summary.totals.food_cost !== undefined && (
              <div className="bg-white border border-slate-200 rounded-2xl p-3">
                <div className="text-[11px] text-slate-500">Food Cost</div>
                <div className="text-lg font-bold text-emerald-700">₹{summary.totals.food_cost.toLocaleString()}</div>
              </div>
            )}
            {summary.totals.waste_cost !== undefined && (
              <div className="bg-white border border-slate-200 rounded-2xl p-3">
                <div className="text-[11px] text-slate-500">Waste Cost</div>
                <div className="text-lg font-bold text-rose-700">₹{summary.totals.waste_cost.toLocaleString()}</div>
              </div>
            )}
            <div className="bg-white border border-slate-200 rounded-2xl p-3">
              <div className="text-[11px] text-slate-500">Waste % of Food Cost</div>
              <div className="text-lg font-bold text-amber-700">
                {(
                  summary.totals.waste_pct_of_food_cost ??
                  (summary.totals.food_cost && summary.totals.food_cost > 0
                    ? Number((((summary.totals.waste_cost ?? 0) / summary.totals.food_cost) * 100).toFixed(2))
                    : 0)
                ).toFixed(1)}%
              </div>
            </div>
            <div className="bg-amber-50 border border-amber-200 rounded-2xl p-3">
              <div className="text-[11px] text-amber-800">Pending Approvals</div>
              <div className="text-lg font-bold text-amber-900">{summary.pending_approvals_count}</div>
            </div>
          </div>

          {/* Food Cost Trend Chart (₹) */}
          <div className="bg-white border border-slate-200 rounded-2xl p-3.5">
            <div className="text-xs font-bold text-slate-800 mb-2">Daily Food Cost Trend (₹)</div>
            {summary.daily_trend.length === 0 ? (
              <div className="text-xs text-slate-400 py-6 text-center">No entries yet in range.</div>
            ) : (
              <div className="h-44 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={summary.daily_trend.slice(-14)}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} tickFormatter={(v) => String(v).slice(5)} />
                    <YAxis tick={{ fontSize: 10 }} width={40} />
                    <Tooltip formatter={(v) => [`₹${Number(v).toLocaleString()}`, "Food Cost"]} />
                    <Bar dataKey="food_cost" name="Food Cost (₹)" fill="#059669" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          {/* Waste Cost Trend Chart (₹) */}
          <div className="bg-white border border-slate-200 rounded-2xl p-3.5">
            <div className="text-xs font-bold text-slate-800 mb-2">Daily Waste Cost Trend (₹)</div>
            {summary.daily_trend.length === 0 ? (
              <div className="text-xs text-slate-400 py-6 text-center">No waste data yet.</div>
            ) : (
              <div className="h-40 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={summary.daily_trend.slice(-14)}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} tickFormatter={(v) => String(v).slice(5)} />
                    <YAxis tick={{ fontSize: 10 }} width={36} />
                    <Tooltip formatter={(v) => [`₹${Number(v).toLocaleString()}`, "Waste Cost"]} />
                    <Bar dataKey="waste_cost" name="Waste Cost (₹)" fill="#d97706" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </>
      )}

      {/* Entry History Table */}
      <div className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-2">
        <div className="text-xs font-bold text-slate-800">Recent Entry History</div>
        {entries.length === 0 ? (
          <div className="text-xs text-slate-500">No entries recorded yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-[11px] text-left">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-1.5 pr-2">Date</th>
                  <th className="py-1.5 pr-2">Item</th>
                  <th className="py-1.5 pr-2">Used</th>
                  <th className="py-1.5 pr-2">Waste</th>
                  <th className="py-1.5">Status</th>
                </tr>
              </thead>
              <tbody>
                {entries.map((e) => (
                  <tr key={e.id} className="border-b border-slate-100">
                    <td className="py-1.5 pr-2 whitespace-nowrap">{e.entry_date}</td>
                    <td className="py-1.5 pr-2 font-medium">{e.item_name || e.item_id}</td>
                    <td className="py-1.5 pr-2">{e.consumption}</td>
                    <td className="py-1.5 pr-2">{e.wasted}</td>
                    <td className="py-1.5 capitalize">{e.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Audit Log */}
      <div className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-2">
        <div className="text-xs font-bold text-slate-800">Audit Log</div>
        {audit.length === 0 ? (
          <div className="text-xs text-slate-500">No audit events yet.</div>
        ) : (
          <div className="space-y-1.5">
            {audit.map((a) => (
              <div key={a.id} className="text-[11px] border-b border-slate-100 pb-1.5">
                <div className="font-semibold text-slate-800">{a.action}</div>
                <div className="text-slate-500">
                  {a.entity} #{a.entity_id ?? "-"} · {a.at?.slice(0, 19).replace("T", " ")}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
