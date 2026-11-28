import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ArrowRight, Bell, CheckCircle2, X } from "lucide-react";
import { api, ApiError } from "../api/client";
import { Badge } from "../components/Badge";
import { EmptyState } from "../components/EmptyState";
import { SkeletonCards } from "../components/Skeleton";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type { AlertItem } from "../types";

export function AlertsPage() {
  const { selectedRid } = useAuth();
  const { showToast } = useToast();
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [asOfDate, setAsOfDate] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(() => {
    if (!selectedRid) {
      setLoading(false);
      return;
    }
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
    return <EmptyState icon={<Bell className="w-4 h-4" />} message="Select or create a restaurant first." />;
  }

  const handleDismiss = async (key: string) => {
    try {
      await api.dismissAlert(selectedRid, key, asOfDate || undefined);
      setAlerts((prev) => prev.filter((a) => a.key !== key));
      window.dispatchEvent(new Event("smartstock:alerts-updated"));
      showToast("Alert dismissed for today", "info");
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Could not dismiss alert.");
    }
  };

  const severityCardStyle = (sev: AlertItem["severity"]) => {
    if (sev === "high") return "border-bad/40 bg-bad-bg/45";
    if (sev === "medium") return "border-warn/40 bg-warn-bg/45";
    return "border-line bg-card";
  };

  const severityTone = (sev: AlertItem["severity"]) => {
    if (sev === "high") return "bad" as const;
    if (sev === "medium") return "warn" as const;
    return "info" as const;
  };

  return (
    <div className="space-y-3.5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Bell className="w-5 h-5 text-warn shrink-0" />
          <div>
            <h1 className="ss-page-title">Operational Alerts</h1>
            <p className="text-xs text-muted">{asOfDate ? `Evaluated for ${asOfDate}` : "Checking stock & approvals..."}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={load}
          className="ss-btn ss-btn-secondary min-h-[38px] px-3 text-xs"
        >
          Refresh
        </button>
      </div>

      {err && <div className="text-xs text-bad bg-bad-bg border border-bad/25 rounded-ctl p-3 ss-shake">{err}</div>}

      {loading ? (
        <SkeletonCards count={3} lines={2} />
      ) : alerts.length === 0 ? (
        <EmptyState icon={<CheckCircle2 className="w-4 h-4" />} message="All clear! No active alerts for today." tone="ok" />
      ) : (
        <div className="space-y-2.5">
          {alerts.map((a, idx) => (
            <div
              key={a.key}
              style={{ animationDelay: `${Math.min(idx, 7) * 70}ms` }}
              className={`ss-card ss-slide-in space-y-2 ${severityCardStyle(a.severity)}`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="space-y-1.5 min-w-0">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <Badge tone={severityTone(a.severity)}>{a.severity}</Badge>
                    {a.cost_impact !== undefined && (
                      <Badge tone="bad">₹{a.cost_impact.toLocaleString("en-IN")} impact</Badge>
                    )}
                  </div>
                  <div className="ss-card-title flex items-center gap-1.5">
                    <AlertTriangle className="w-4 h-4 text-warn shrink-0" />
                    <span>{a.title}</span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => handleDismiss(a.key)}
                  title="Dismiss for today"
                  aria-label={`Dismiss ${a.title}`}
                  className="p-1.5 rounded-ctl text-muted hover:bg-bg hover:text-text"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              <p className="text-xs text-text/90">{a.detail}</p>

              <div className="flex items-center justify-between pt-1">
                <Link
                  to={a.target_route}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-brand hover:underline"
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
