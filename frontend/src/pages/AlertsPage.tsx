import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ArrowRight, Bell, CheckCircle2, X } from "lucide-react";
import { api, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { AlertItem } from "../types";

export function AlertsPage() {
  const { selectedRid } = useAuth();
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [asOfDate, setAsOfDate] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(() => {
    if (!selectedRid) return;
    setLoading(true);
    setErr(null);
    api
      .getAlerts(selectedRid)
      .then((res) => {
        setAlerts(res.alerts);
        setAsOfDate(res.date);
      })
      .catch((e) => setErr(e instanceof ApiError ? e.message : "Failed to load alerts."))
      .finally(() => setLoading(false));
  }, [selectedRid]);

  useEffect(() => {
    load();
  }, [load]);

  if (!selectedRid) {
    return <div className="text-sm text-slate-600 p-3">Select or create a restaurant first.</div>;
  }

  const handleDismiss = async (key: string) => {
    try {
      await api.dismissAlert(selectedRid, key, asOfDate || undefined);
      setAlerts((prev) => prev.filter((a) => a.key !== key));
      window.dispatchEvent(new Event("smartstock:alerts-updated"));
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Could not dismiss alert.");
    }
  };

  const severityStyle = (sev: AlertItem["severity"]) => {
    if (sev === "high") return "border-rose-300 bg-rose-50/60";
    if (sev === "medium") return "border-amber-300 bg-amber-50/50";
    return "border-slate-200 bg-white";
  };

  const severityBadge = (sev: AlertItem["severity"]) => {
    if (sev === "high") return "bg-rose-100 text-rose-800";
    if (sev === "medium") return "bg-amber-100 text-amber-800";
    return "bg-sky-100 text-sky-800";
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Bell className="w-5 h-5 text-amber-600" />
          <div>
            <h1 className="text-lg font-bold text-slate-900">Operational Alerts</h1>
            <p className="text-xs text-slate-500">{asOfDate ? `Evaluated for ${asOfDate}` : "Checking stock & approvals..."}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={load}
          className="px-2.5 py-1.5 rounded-xl border border-slate-300 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          Refresh
        </button>
      </div>

      {err && <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-3">{err}</div>}

      {loading ? (
        <div className="text-xs text-slate-500 py-8 text-center">Checking alerts...</div>
      ) : alerts.length === 0 ? (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-900 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
          <span>All clear! No active alerts for today.</span>
        </div>
      ) : (
        <div className="space-y-2.5">
          {alerts.map((a) => (
            <div key={a.key} className={`rounded-2xl border p-3.5 space-y-2 ${severityStyle(a.severity)}`}>
              <div className="flex items-start justify-between gap-2">
                <div className="space-y-1 min-w-0">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <span className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${severityBadge(a.severity)}`}>
                      {a.severity}
                    </span>
                    {a.cost_impact !== undefined && (
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-900 text-white">
                        ₹{a.cost_impact.toLocaleString()} impact
                      </span>
                    )}
                  </div>
                  <div className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
                    <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />
                    <span>{a.title}</span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => handleDismiss(a.key)}
                  title="Dismiss for today"
                  aria-label={`Dismiss ${a.title}`}
                  className="p-1 rounded-lg text-slate-500 hover:bg-white/80 hover:text-slate-900"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              <p className="text-xs text-slate-700">{a.detail}</p>

              <div className="flex items-center justify-between pt-1">
                <Link
                  to={a.target_route}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700 hover:text-emerald-800"
                >
                  <span>{a.action_hint}</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
