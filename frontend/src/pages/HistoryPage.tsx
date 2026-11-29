import React, { useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import { Badge } from "../components/Badge";
import { CountUp } from "../components/CountUp";
import { SkeletonCards, SkeletonMetricGrid } from "../components/Skeleton";
import { useAuth } from "../context/AuthContext";
import { useFirstEnter } from "../lib/motion";
import type { AuditLogItem, DailyEntry, ReportSummaryResponse } from "../types";

export function HistoryPage() {
  const { selectedRid } = useAuth();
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
    setLoading(true);
    setErr(null);
    Promise.all([
      api.getReportSummary(selectedRid),
      api.listEntries(selectedRid),
      api.getAudit(selectedRid),
    ])
      .then(([rep, ent, aud]) => {
        setSummary(rep);
        setEntries(ent.entries.slice(0, 20));
        setAudit(aud.logs.slice(0, 10));
      })
      .catch((e) => setErr(e instanceof ApiError ? e.message : "Failed to load history."))
      .finally(() => setLoading(false));
  }, [selectedRid]);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="ss-page-title">Restaurant History</h1>
        <p className="text-xs text-muted">Quantities &amp; audit trail (cost fields excluded for managers).</p>
      </div>

      {err && <div className="text-xs text-bad bg-bad-bg border border-bad/25 rounded-ctl p-3">{err}</div>}

      {loading ? (
        <div className="space-y-3">
          <SkeletonMetricGrid count={2} />
          <SkeletonCards count={2} lines={2} />
        </div>
      ) : (
        <>
          {summary && (
            <div className="grid grid-cols-2 gap-2.5">
              <div
                style={enter.cardStyle(0)}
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
              <div style={enter.cardStyle(1)} className={`ss-card ${enter.cardClass}`}>
                <div className="ss-label">Logged Days Range</div>
                <div className="text-sm font-semibold text-text mt-1">
                  {summary.from} → {summary.to}
                </div>
              </div>
            </div>
          )}

          <div style={enter.cardStyle(2)} className={`ss-card space-y-2 ${enter.cardClass}`}>
            <div className="ss-card-title">Entries</div>
            {entries.length === 0 ? (
              <div className="text-xs text-muted">No entries recorded.</div>
            ) : (
              <div className="space-y-2">
                {entries.map((e) => (
                  <div key={e.id} className="text-xs border-b border-line/60 pb-2 flex items-center justify-between gap-2">
                    <div>
                      <span className="font-semibold text-text">{e.item_name || e.item_id}</span> ·{" "}
                      <span className="text-muted">{e.entry_date}</span>
                      {(e.opening_source === "scale" || e.closing_source === "scale") && (
                        <Badge tone="info" className="ml-1.5">Scale</Badge>
                      )}
                      <div className="text-[11px] text-muted">
                        Used {e.consumption} · Waste {e.wasted}
                      </div>
                    </div>
                    <Badge tone={e.status === "approved" ? "ok" : "warn"}>{e.status}</Badge>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div style={enter.cardStyle(3)} className={`ss-card space-y-2 ${enter.cardClass}`}>
            <div className="ss-card-title">Audit Log</div>
            {audit.length === 0 ? (
              <div className="text-xs text-muted">No audit events yet.</div>
            ) : (
              audit.map((a) => (
                <div key={a.id} className="text-[11px] border-b border-line/60 pb-1.5">
                  <div className="font-semibold text-text">{a.label || a.action}</div>
                  <div className="text-muted">
                    {a.user_name ? `${a.user_name} · ` : ""}
                    {a.at?.slice(0, 19).replace("T", " ")}
                  </div>
                </div>
              ))
            )}
          </div>
        </>
      )}
    </div>
  );
}
