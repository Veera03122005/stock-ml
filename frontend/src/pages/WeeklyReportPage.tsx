import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowLeft, Download, FileText, Mail } from "lucide-react";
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
import { ActionButton } from "../components/ActionButton";
import { CountUp } from "../components/CountUp";
import { EmptyState } from "../components/EmptyState";
import { SkeletonCards, SkeletonMetricGrid } from "../components/Skeleton";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import { useToast } from "../context/ToastContext";
import { useFirstEnter } from "../lib/motion";
import type { WeeklyReportResponse } from "../types";

function defaultWeekStartIso(): string {
  const now = new Date();
  const day = now.getDay();
  const diffToPrevMon = (day === 0 ? 6 : day - 1) + 7;
  now.setDate(now.getDate() - diffToPrevMon);
  return now.toISOString().slice(0, 10);
}

export function WeeklyReportPage() {
  const { selectedRid } = useAuth();
  const { palette, resolvedTheme } = useTheme();
  const { showToast } = useToast();
  const navigate = useNavigate();
  const [weekStart, setWeekStart] = useState(defaultWeekStartIso);
  const [report, setReport] = useState<WeeklyReportResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState(false);
  const [pdfTick, setPdfTick] = useState(0);
  const [emailing, setEmailing] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const enter = useFirstEnter(Boolean(report && !loading));

  useEffect(() => {
    if (!selectedRid) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setErr(null);
    api
      .getWeeklyReport(selectedRid, weekStart)
      .then(setReport)
      .catch((e) => setErr(e instanceof ApiError ? e.message : "Failed to load weekly report."))
      .finally(() => setLoading(false));
  }, [selectedRid, weekStart]);

  if (!selectedRid) {
    return <EmptyState icon={<FileText className="w-4 h-4" />} message="Select or create a restaurant first." />;
  }

  const handleDownloadPdf = async () => {
    setDownloading(true);
    setErr(null);
    try {
      await api.downloadWeeklyReportPdf(selectedRid, weekStart);
      setPdfTick((k) => k + 1);
      showToast("PDF downloaded", "ok");
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Could not download PDF.");
    } finally {
      setDownloading(false);
    }
  };

  const handleEmail = async () => {
    setEmailing(true);
    setErr(null);
    try {
      const res = await api.emailWeeklyReport(selectedRid, weekStart);
      showToast(`Weekly PDF emailed to ${res.to}.`, "ok");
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
            className="ss-btn ss-btn-secondary min-h-[38px] px-2.5"
            aria-label="Back to Overview"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <div>
            <h1 className="ss-page-title">Weekly Owner Report</h1>
            <p className="text-xs text-muted">
              {report ? `${report.week_start} → ${report.week_end}` : "7-day operational rollup"}
            </p>
          </div>
        </div>
        <input
          type="date"
          value={weekStart}
          onChange={(e) => {
            setErr(null);
            setWeekStart(e.target.value);
          }}
          className="ss-input min-h-[38px] px-2.5 py-1 text-xs"
        />
      </div>

      <div className="flex gap-2">
        <ActionButton
          type="button"
          onClick={handleDownloadPdf}
          loading={downloading}
          successTrigger={pdfTick}
          successLabel="PDF downloaded"
          icon={<Download className="w-4 h-4" />}
          className="flex-1 text-xs"
        >
          Download PDF
        </ActionButton>
        {report?.email_enabled && (
          <ActionButton
            type="button"
            variant="secondary"
            onClick={handleEmail}
            loading={emailing}
            icon={<Mail className="w-4 h-4" />}
            className="text-xs"
          >
            Email to me
          </ActionButton>
        )}
      </div>

      {err && <div className="text-xs text-bad bg-bad-bg border border-bad/25 rounded-ctl p-3 ss-shake">{err}</div>}

      {loading ? (
        <div className="space-y-3">
          <SkeletonMetricGrid count={3} />
          <SkeletonCards count={3} lines={2} />
        </div>
      ) : (
        report && (
          <>
            <div className="grid grid-cols-3 gap-2">
              <div style={enter.cardStyle(0)} className={`ss-card p-3 ${enter.cardClass}`}>
                <div className="ss-label text-[11px]">Food Cost</div>
                <div className="text-base font-semibold tabular-nums text-text mt-0.5">
                  ₹<CountUp value={report.summary.food_cost} format={(v) => Math.round(v).toLocaleString("en-IN")} />
                </div>
              </div>
              <div style={enter.cardStyle(1)} className={`ss-card p-3 ${enter.cardClass}`}>
                <div className="ss-label text-[11px]">Waste Cost</div>
                <div className="text-base font-semibold tabular-nums text-bad mt-0.5">
                  ₹<CountUp value={report.summary.waste_cost} format={(v) => Math.round(v).toLocaleString("en-IN")} />
                </div>
              </div>
              <div style={enter.cardStyle(2)} className={`ss-card p-3 ${enter.cardClass}`}>
                <div className="ss-label text-[11px]">Waste % Cost</div>
                <div className="text-base font-semibold tabular-nums text-warn mt-0.5">
                  <CountUp value={report.summary.waste_pct_of_food_cost} format={(v) => `${v.toFixed(1)}%`} />
                </div>
              </div>
            </div>

            <div style={enter.cardStyle(3)} className={`ss-card ${enter.cardClass}`}>
              <div className="ss-card-title mb-2">Consumption vs Previous Week</div>
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%" key={`wr-${resolvedTheme}`}>
                  <BarChart data={report.consumption_by_item} margin={{ top: 6, right: 6, left: 0, bottom: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={palette.line} />
                    <XAxis
                      dataKey="item_name"
                      interval={0}
                      angle={-30}
                      textAnchor="end"
                      height={58}
                      tick={{ fontSize: 10, fill: palette.muted }}
                      tickFormatter={(v) => {
                        const s = String(v);
                        return s.length > 12 ? `${s.slice(0, 11)}…` : s;
                      }}
                    />
                    <YAxis tick={{ fontSize: 10, fill: palette.muted }} width={32} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: palette.card,
                        borderColor: palette.line,
                        color: palette.text,
                        borderRadius: 12,
                        fontSize: 12,
                      }}
                    />
                    <Bar dataKey="prev_qty" name="Prev week" fill={palette.info} radius={[4, 4, 0, 0]} />
                    <Bar dataKey="qty" name="This week" fill={palette.brand} radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div style={enter.cardStyle(4)} className={`ss-card space-y-2 ${enter.cardClass}`}>
              <div className="ss-card-title">Top 3 Wasted Items</div>
              {report.top_wasted_items.length === 0 ? (
                <div className="text-xs text-muted">No waste recorded this week.</div>
              ) : (
                report.top_wasted_items.map((w) => (
                  <div key={w.item_id} className="flex items-center justify-between text-xs border-t border-line pt-1.5">
                    <span className="font-medium text-text">
                      {w.item_name} ({w.qty} {w.unit})
                    </span>
                    <span className="font-semibold tabular-nums text-bad">₹{w.waste_cost.toLocaleString("en-IN")}</span>
                  </div>
                ))
              )}
            </div>

            <div style={enter.cardStyle(5)} className={`ss-card space-y-2 ${enter.cardClass}`}>
              <div className="ss-card-title flex items-center gap-1.5">
                <FileText className="w-4 h-4 text-brand" />
                <span>Forecast Accuracy</span>
              </div>
              <p className="text-[11px] text-muted italic">{report.forecast_accuracy.label}</p>
              <div className="space-y-1">
                {report.forecast_accuracy.items.map((a) => (
                  <div key={a.item_id} className="flex items-center justify-between text-xs border-t border-line pt-1.5">
                    <span className="text-muted">
                      {a.item_name} ({a.days}d)
                    </span>
                    <span className="font-semibold text-text">
                      {a.wape !== null ? `${(a.wape * 100).toFixed(1)}% WAPE` : "Not enough data"}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <div style={enter.cardStyle(6)} className={`ss-card space-y-2 text-xs ${enter.cardClass}`}>
              <div className="ss-card-title">Data Discipline &amp; Operations</div>
              <div className="grid grid-cols-3 gap-2 text-center">
                <div className="rounded-ctl bg-bg border border-line p-2">
                  <div className="ss-label text-[11px]">Missing Days</div>
                  <div className="font-semibold text-text tabular-nums">
                    <CountUp value={report.data_discipline.missing_entry_days} />
                  </div>
                </div>
                <div className="rounded-ctl bg-bg border border-line p-2">
                  <div className="ss-label text-[11px]">Late Approvals</div>
                  <div className="font-semibold text-text tabular-nums">
                    <CountUp value={report.data_discipline.late_approvals} />
                  </div>
                </div>
                <div className="rounded-ctl bg-bg border border-line p-2">
                  <div className="ss-label text-[11px]">Corrections</div>
                  <div className="font-semibold text-text tabular-nums">
                    <CountUp value={report.data_discipline.corrections_made} />
                  </div>
                </div>
              </div>
              {report.stockout_signals.length > 0 && (
                <div className="text-[11px] text-warn bg-warn-bg border border-warn/25 rounded-ctl p-2">
                  Zero closing days: {report.stockout_signals.map((s) => `${s.item_name} (${s.zero_closing_days}d)`).join(", ")}
                </div>
              )}
              {report.orders_sent.length > 0 && (
                <div className="text-[11px] text-muted">
                  Orders sent: {report.orders_sent.map((o) => `${o.supplier_name} (${o.count})`).join(", ")}
                </div>
              )}
            </div>
          </>
        )
      )}
    </div>
  );
}
