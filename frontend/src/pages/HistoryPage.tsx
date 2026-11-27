import React, { useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { AuditLogItem, DailyEntry, ReportSummaryResponse } from "../types";

export function HistoryPage() {
  const { selectedRid } = useAuth();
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
        setEntries(ent.entries.slice(0, 20));
        setAudit(aud.logs.slice(0, 10));
      })
      .catch((e) => setErr(e instanceof ApiError ? e.message : "Failed to load history."));
  }, [selectedRid]);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-bold text-slate-900">Restaurant History</h1>
        <p className="text-xs text-slate-500">Quantities &amp; audit trail (cost fields excluded for managers).</p>
      </div>

      {err && <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-3">{err}</div>}

      {summary && (
        <div className="grid grid-cols-2 gap-2.5">
          <div className="bg-white border border-slate-200 rounded-2xl p-3">
            <div className="text-[11px] text-slate-500">Total Consumption</div>
            <div className="text-lg font-bold text-slate-900">{summary.totals.consumption_qty.toLocaleString()}</div>
          </div>
          <div className="bg-white border border-slate-200 rounded-2xl p-3">
            <div className="text-[11px] text-slate-500">Total Waste</div>
            <div className="text-lg font-bold text-amber-700">{summary.totals.waste_qty.toLocaleString()}</div>
          </div>
        </div>
      )}

      <div className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-2">
        <div className="text-xs font-bold text-slate-800">Entries</div>
        {entries.length === 0 ? (
          <div className="text-xs text-slate-500">No entries recorded.</div>
        ) : (
          <div className="space-y-1.5">
            {entries.map((e) => (
              <div key={e.id} className="text-xs border-b border-slate-100 pb-1.5 flex items-center justify-between">
                <div>
                  <span className="font-semibold">{e.item_name || e.item_id}</span> · {e.entry_date}
                  <div className="text-[11px] text-slate-500">
                    Used {e.consumption} · Waste {e.wasted}
                  </div>
                </div>
                <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">
                  {e.status}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-2">
        <div className="text-xs font-bold text-slate-800">Audit Log</div>
        {audit.length === 0 ? (
          <div className="text-xs text-slate-500">No audit events yet.</div>
        ) : (
          audit.map((a) => (
            <div key={a.id} className="text-[11px] border-b border-slate-100 pb-1.5">
              <div className="font-semibold text-slate-800">{a.action}</div>
              <div className="text-slate-500">{a.at?.slice(0, 19).replace("T", " ")}</div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
