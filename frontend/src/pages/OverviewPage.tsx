import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { BarChart3, FileText, Scale } from "lucide-react";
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
import { Badge } from "../components/Badge";
import { CountUp } from "../components/CountUp";
import { EmptyState } from "../components/EmptyState";
import { SkeletonCards, SkeletonMetricGrid } from "../components/Skeleton";
import { TodayPrepCard } from "../components/TodayPrepCard";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import { useFirstEnter } from "../lib/motion";
import type { AuditLogItem, DailyEntry, ReportSummaryResponse } from "../types";

export function OverviewPage() {
  const { selectedRid, selectedRestaurant } = useAuth();
  const { palette, resolvedTheme } = useTheme();
  const [summary, setSummary] = useState<ReportSummaryResponse | null>(null);
  const [entries, setEntries] = useState<DailyEntry[]>([]);
  const [audit, setAudit] = useState<AuditLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const enter = useFirstEnter(Boolean(summary && !loading));

  useEffect(() => {
    if (!selectedRid) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setErr(null);
    Promise.all([
      api.getReportSummary(selectedRid),
      api.listEntries(selectedRid),
      api.getAudit(selectedRid),
    ])
      .then(([rep, ent, aud]) => {
        if (cancelled) return;
        setSummary(rep);
        setEntries(ent.entries.slice(0, 15));
        setAudit(aud.logs.slice(0, 10));
      })
      .catch((e) => {
        if (!cancelled) setErr(e instanceof ApiError ? e.message : "Failed to load overview.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedRid]);

  if (!selectedRid) {
    return (
      <EmptyState
        icon={<BarChart3 className="w-4 h-4" />}
        message="No restaurant selected. Go to Restaurants to create your first restaurant."
      />
    );
  }

  const wastePct =
    summary?.totals.waste_pct_of_food_cost ??
    (summary?.totals.food_cost && summary.totals.food_cost > 0
      ? Number((((summary.totals.waste_cost ?? 0) / summary.totals.food_cost) * 100).toFixed(2))
      : 0);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h1 className="ss-page-title">Restaurant Overview</h1>
          <p className="text-xs text-muted">
            {selectedRestaurant?.name} · {summary ? `${summary.from} → ${summary.to}` : "Last 30 days"}
          </p>
        </div>
        <Link
          to="/reports/weekly"
          className="ss-btn ss-btn-secondary min-h-[38px] px-3 text-xs bg-brand-soft border-brand/25 text-brand shrink-0"
        >
          <FileText className="w-3.5 h-3.5" />
          Weekly PDF
        </Link>
      </div>

      {err && <div className="text-xs text-bad bg-bad-bg border border-bad/25 rounded-ctl p-3">{err}</div>}

      <TodayPrepCard rid={selectedRid} />

      {selectedRestaurant?.entry_mode === "sensor" && summary?.sensor && (
        <div className="ss-card border-info/30 bg-info-bg/35 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <div className="ss-card-title text-info flex items-center gap-1.5">
              <Scale className="w-4 h-4 shrink-0" />
              <span>SmartScale Sensor Status</span>
            </div>
            <Badge tone={summary.sensor.devices_online > 0 ? "ok" : "warn"}>
              {summary.sensor.devices_online}/{summary.sensor.devices_total} online
            </Badge>
          </div>
          <div className="grid grid-cols-2 gap-2 text-xs">
            <div className="rounded-ctl bg-card border border-line p-2.5">
              <div className="ss-label text-[11px]">Readings today</div>
              <div className="text-base font-semibold tabular-nums text-text mt-0.5">
                {summary.sensor.readings_today}
              </div>
            </div>
            <div className="rounded-ctl bg-card border border-line p-2.5">
              <div className="ss-label text-[11px]">Scale kg entries (7d)</div>
              <div className="text-base font-semibold tabular-nums text-brand mt-0.5">
                {summary.sensor.scale_coverage_pct}%
              </div>
            </div>
          </div>
        </div>
      )}

      {loading ? (
        <div className="space-y-3">
          <SkeletonMetricGrid count={4} />
          <SkeletonCards count={2} lines={3} />
        </div>
      ) : (
        summary && (
          <>
            <div className="grid grid-cols-2 gap-2.5">
              {summary.totals.food_cost !== undefined && (
                <div style={enter.cardStyle(0)} className={`ss-card ${enter.cardClass}`}>
                  <div className="ss-label">Food Cost</div>
                  <div className="ss-key-number text-brand mt-1">
                    ₹<CountUp value={summary.totals.food_cost} format={(v) => Math.round(v).toLocaleString("en-IN")} />
                  </div>
                </div>
              )}
              {summary.totals.waste_cost !== undefined && (
                <div style={enter.cardStyle(1)} className={`ss-card ${enter.cardClass}`}>
                  <div className="ss-label">Waste Cost</div>
                  <div className="ss-key-number text-bad mt-1">
                    ₹<CountUp value={summary.totals.waste_cost} format={(v) => Math.round(v).toLocaleString("en-IN")} />
                  </div>
                </div>
              )}
              <div style={enter.cardStyle(2)} className={`ss-card ${enter.cardClass}`}>
                <div className="ss-label">Waste % of Food Cost</div>
                <div className="ss-key-number text-warn mt-1">
                  <CountUp value={wastePct} format={(v) => `${v.toFixed(1)}%`} />
                </div>
              </div>
              <div
                style={enter.cardStyle(3)}
                className={`ss-card ${
                  summary.pending_approvals_count > 0 ? "bg-warn-bg border-warn/25" : ""
                } ${enter.cardClass}`}
              >
                <div className={`ss-label ${summary.pending_approvals_count > 0 ? "text-warn" : ""}`}>
                  Pending Approvals
                </div>
                <div
                  className={`ss-key-number mt-1 ${
                    summary.pending_approvals_count > 0 ? "text-warn" : "text-text"
                  }`}
                >
                  <CountUp value={summary.pending_approvals_count} />
                </div>
              </div>
            </div>

            <div style={enter.cardStyle(4)} className={`ss-card ${enter.cardClass}`}>
              <div className="ss-card-title mb-2">Daily Food Cost Trend (₹)</div>
              {summary.daily_trend.length === 0 ? (
                <div className="text-xs text-muted py-6 text-center">No entries yet in range.</div>
              ) : (
                <div className="h-44 w-full">
                  <ResponsiveContainer width="100%" height="100%" key={`fc-${resolvedTheme}`}>
                    <BarChart data={summary.daily_trend.slice(-14)}>
                      <CartesianGrid strokeDasharray="3 3" stroke={palette.line} />
                      <XAxis dataKey="date" tick={{ fontSize: 10, fill: palette.muted }} tickFormatter={(v) => String(v).slice(5)} />
                      <YAxis tick={{ fontSize: 10, fill: palette.muted }} width={40} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: palette.card,
                          borderColor: palette.line,
                          color: palette.text,
                          borderRadius: 12,
                          fontSize: 12,
                        }}
                        formatter={(v) => [`₹${Number(v).toLocaleString("en-IN")}`, "Food Cost"]}
                      />
                      <Bar dataKey="food_cost" name="Food Cost (₹)" fill={palette.brand} radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div style={enter.cardStyle(5)} className={`ss-card ${enter.cardClass}`}>
              <div className="ss-card-title mb-2">Daily Waste Cost Trend (₹)</div>
              {summary.daily_trend.length === 0 ? (
                <div className="text-xs text-muted py-6 text-center">No waste data yet.</div>
              ) : (
                <div className="h-40 w-full">
                  <ResponsiveContainer width="100%" height="100%" key={`wc-${resolvedTheme}`}>
                    <BarChart data={summary.daily_trend.slice(-14)}>
                      <CartesianGrid strokeDasharray="3 3" stroke={palette.line} />
                      <XAxis dataKey="date" tick={{ fontSize: 10, fill: palette.muted }} tickFormatter={(v) => String(v).slice(5)} />
                      <YAxis tick={{ fontSize: 10, fill: palette.muted }} width={36} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: palette.card,
                          borderColor: palette.line,
                          color: palette.text,
                          borderRadius: 12,
                          fontSize: 12,
                        }}
                        formatter={(v) => [`₹${Number(v).toLocaleString("en-IN")}`, "Waste Cost"]}
                      />
                      <Bar dataKey="waste_cost" name="Waste Cost (₹)" fill={palette.bad} radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div style={enter.cardStyle(6)} className={`ss-card space-y-2 ${enter.cardClass}`}>
              <div className="ss-card-title">Recent Entry History</div>
              {entries.length === 0 ? (
                <div className="text-xs text-muted">No entries recorded yet.</div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-[11px] text-left">
                    <thead>
                      <tr className="border-b border-line text-muted">
                        <th className="py-1.5 pr-2">Date</th>
                        <th className="py-1.5 pr-2">Item</th>
                        <th className="py-1.5 pr-2">Used</th>
                        <th className="py-1.5 pr-2">Waste</th>
                        <th className="py-1.5">Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {entries.map((e) => (
                        <tr key={e.id} className="border-b border-line/60">
                          <td className="py-1.5 pr-2 whitespace-nowrap text-muted">{e.entry_date}</td>
                          <td className="py-1.5 pr-2 font-medium text-text">{e.item_name || e.item_id}</td>
                          <td className="py-1.5 pr-2 tabular-nums text-text">{e.consumption}</td>
                          <td className="py-1.5 pr-2 tabular-nums text-text">{e.wasted}</td>
                          <td className="py-1.5 capitalize text-muted">{e.status}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div style={enter.cardStyle(7)} className={`ss-card space-y-2 ${enter.cardClass}`}>
              <div className="ss-card-title">Audit Log</div>
              {audit.length === 0 ? (
                <div className="text-xs text-muted">No audit events yet.</div>
              ) : (
                <div className="space-y-1.5">
                  {audit.map((a) => (
                    <div key={a.id} className="text-[11px] border-b border-line/60 pb-1.5">
                      <div className="font-semibold text-text">{a.label || a.action}</div>
                      <div className="text-muted">
                        {a.user_name ? `${a.user_name} · ` : ""}
                        {a.at?.slice(0, 19).replace("T", " ")}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        )
      )}
    </div>
  );
}
