import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowLeft, CheckCircle2, Download, FileText, Mail } from "lucide-react";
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
import { useAuth } from "../context/AuthContext";
import type { WeeklyReportResponse } from "../types";

function defaultWeekStartIso(): string {
  const now = new Date();
  const day = now.getDay(); // 0=Sun..6=Sat
  const diffToPrevMon = (day === 0 ? 6 : day - 1) + 7;
  now.setDate(now.getDate() - diffToPrevMon);
  return now.toISOString().slice(0, 10);
}

export function WeeklyReportPage() {
  const { selectedRid } = useAuth();
  const navigate = useNavigate();
  const [weekStart, setWeekStart] = useState(defaultWeekStartIso);
  const [report, setReport] = useState<WeeklyReportResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [emailing, setEmailing] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedRid) return;
    setLoading(true);
    setErr(null);
    setMsg(null);
    api
      .getWeeklyReport(selectedRid, weekStart)
      .then(setReport)
      .catch((e) => setErr(e instanceof ApiError ? e.message : "Failed to load weekly report."))
      .finally(() => setLoading(false));
  }, [selectedRid, weekStart]);

  if (!selectedRid) {
    return <div className="text-sm text-slate-600 p-3">Select or create a restaurant first.</div>;
  }

  const handleDownloadPdf = async () => {
    setDownloading(true);
    setErr(null);
    try {
      await api.downloadWeeklyReportPdf(selectedRid, weekStart);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Could not download PDF.");
    } finally {
      setDownloading(false);
    }
  };

  const handleEmail = async () => {
    setEmailing(true);
    setErr(null);
    setMsg(null);
    try {
      const res = await api.emailWeeklyReport(selectedRid, weekStart);
      setMsg(`Weekly PDF emailed to ${res.to}.`);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Could not email report.");
    } finally {
      setEmailing(false);
    }
  };

  return (
    <div className="space-y-3.5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => navigate("/overview")}
            className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-100"
            aria-label="Back to Overview"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <div>
            <h1 className="text-lg font-bold text-slate-900">Weekly Owner Report</h1>
            <p className="text-xs text-slate-500">
              {report ? `${report.week_start} → ${report.week_end}` : "7-day operational rollup"}
            </p>
          </div>
        </div>
        <input
          type="date"
          value={weekStart}
          onChange={(e) => setWeekStart(e.target.value)}
          className="rounded-xl border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
        />
      </div>

      <div className="flex gap-2">
        <button
          type="button"
          onClick={handleDownloadPdf}
          disabled={downloading}
          className="flex-1 py-2.5 rounded-xl bg-emerald-600 text-white text-xs font-semibold flex items-center justify-center gap-1.5 hover:bg-emerald-700 disabled:opacity-60"
        >
          <Download className="w-4 h-4" />
          {downloading ? "Generating PDF..." : "Download PDF"}
        </button>
        {report?.email_enabled && (
          <button
            type="button"
            onClick={handleEmail}
            disabled={emailing}
            className="px-3 py-2.5 rounded-xl border border-slate-300 bg-white text-slate-800 text-xs font-semibold flex items-center gap-1.5 hover:bg-slate-50 disabled:opacity-60"
          >
            <Mail className="w-4 h-4" />
            {emailing ? "Sending..." : "Email to me"}
          </button>
        )}
      </div>

      {err && <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-3">{err}</div>}
      {msg && (
        <div className="text-xs text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-xl p-3 flex items-center gap-1.5">
          <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
          <span>{msg}</span>
        </div>
      )}

      {loading && <div className="text-xs text-slate-500 py-8 text-center">Building weekly report...</div>}

      {report && !loading && (
        <>
          {/* Costs */}
          <div className="grid grid-cols-3 gap-2">
            <div className="bg-white border border-slate-200 rounded-2xl p-2.5">
              <div className="text-[10px] text-slate-500">Food Cost</div>
              <div className="text-sm font-bold text-slate-900">₹{report.summary.food_cost.toLocaleString()}</div>
            </div>
            <div className="bg-white border border-slate-200 rounded-2xl p-2.5">
              <div className="text-[10px] text-slate-500">Waste Cost</div>
              <div className="text-sm font-bold text-rose-700">₹{report.summary.waste_cost.toLocaleString()}</div>
            </div>
            <div className="bg-white border border-slate-200 rounded-2xl p-2.5">
              <div className="text-[10px] text-slate-500">Waste % Cost</div>
              <div className="text-sm font-bold text-amber-700">{report.summary.waste_pct_of_food_cost}%</div>
            </div>
          </div>

          {/* Consumption Chart */}
          <div className="bg-white border border-slate-200 rounded-2xl p-3.5">
            <div className="text-xs font-bold text-slate-800 mb-2">Consumption vs Previous Week</div>
            <div className="h-44 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={report.consumption_by_item}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="item_name" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 10 }} width={32} />
                  <Tooltip />
                  <Bar dataKey="prev_qty" name="Prev week" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="qty" name="This week" fill="#059669" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Top Wasted Items */}
          <div className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-2">
            <div className="text-xs font-bold text-slate-800">Top 3 Wasted Items</div>
            {report.top_wasted_items.length === 0 ? (
              <div className="text-xs text-slate-500">No waste recorded this week.</div>
            ) : (
              report.top_wasted_items.map((w) => (
                <div key={w.item_id} className="flex items-center justify-between text-xs border-t border-slate-100 pt-1.5">
                  <span className="font-medium text-slate-800">
                    {w.item_name} ({w.qty} {w.unit})
                  </span>
                  <span className="font-bold text-rose-700">₹{w.waste_cost.toLocaleString()}</span>
                </div>
              ))
            )}
          </div>

          {/* Forecast Accuracy */}
          <div className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-2">
            <div className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
              <FileText className="w-4 h-4 text-emerald-600" />
              <span>Forecast Accuracy</span>
            </div>
            <p className="text-[11px] text-slate-500 italic">{report.forecast_accuracy.label}</p>
            <div className="space-y-1">
              {report.forecast_accuracy.items.map((a) => (
                <div key={a.item_id} className="flex items-center justify-between text-xs border-t border-slate-100 pt-1">
                  <span className="text-slate-700">
                    {a.item_name} ({a.days}d)
                  </span>
                  <span className="font-semibold text-slate-900">
                    {a.wape !== null ? `${(a.wape * 100).toFixed(1)}% WAPE` : "Not enough data"}
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Discipline, Stockouts & Orders */}
          <div className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-2 text-xs">
            <div className="font-bold text-slate-800">Data Discipline &amp; Operations</div>
            <div className="grid grid-cols-3 gap-2 text-center">
              <div className="rounded-lg bg-slate-50 p-2">
                <div className="text-[10px] text-slate-500">Missing Days</div>
                <div className="font-bold text-slate-900">{report.data_discipline.missing_entry_days}</div>
              </div>
              <div className="rounded-lg bg-slate-50 p-2">
                <div className="text-[10px] text-slate-500">Late Approvals</div>
                <div className="font-bold text-slate-900">{report.data_discipline.late_approvals}</div>
              </div>
              <div className="rounded-lg bg-slate-50 p-2">
                <div className="text-[10px] text-slate-500">Corrections</div>
                <div className="font-bold text-slate-900">{report.data_discipline.corrections_made}</div>
              </div>
            </div>
            {report.stockout_signals.length > 0 && (
              <div className="text-[11px] text-amber-800 bg-amber-50 rounded-lg p-2">
                Zero closing days: {report.stockout_signals.map((s) => `${s.item_name} (${s.zero_closing_days}d)`).join(", ")}
              </div>
            )}
            {report.orders_sent.length > 0 && (
              <div className="text-[11px] text-slate-700">
                Orders sent: {report.orders_sent.map((o) => `${o.supplier_name} (${o.count})`).join(", ")}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
