import React, { useEffect, useState } from "react";
import { FlaskConical, Info } from "lucide-react";
import { api, ApiError, getApiBaseUrl, getToken } from "../api/client";
import { SkeletonCards } from "../components/Skeleton";
import { useFirstEnter } from "../lib/motion";
import type { EvaluationResponse } from "../types";

function DataTable({ title, rows }: { title: string; rows: Array<Record<string, string | number>> }) {
  if (!rows || rows.length === 0) {
    return (
      <div className="ss-card">
        <div className="ss-card-title mb-1">{title}</div>
        <div className="text-xs text-muted">No table data generated yet.</div>
      </div>
    );
  }
  const cols = Object.keys(rows[0]);
  return (
    <div className="ss-card space-y-2">
      <div className="ss-card-title">{title}</div>
      <div className="overflow-x-auto">
        <table className="w-full text-[11px] text-left">
          <thead>
            <tr className="border-b border-line text-muted">
              {cols.map((c) => (
                <th key={c} className="py-1.5 pr-3 whitespace-nowrap">{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="border-b border-line/60">
                {cols.map((c) => (
                  <td key={c} className="py-1.5 pr-3 whitespace-nowrap text-text">{String(r[c] ?? "")}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function AuthChart({ url, title }: { url: string; title: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    const token = getToken();
    fetch(`${getApiBaseUrl()}${url}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
      .then((r) => (r.ok ? r.blob() : null))
      .then((blob) => {
        if (active && blob) setSrc(URL.createObjectURL(blob));
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [url]);

  return (
    <div className="ss-card space-y-2">
      <div className="ss-card-title">{title}</div>
      {src ? (
        <img src={src} alt={title} className="w-full rounded-ctl border border-line" />
      ) : (
        <div className="text-xs text-muted py-4 text-center">Chart image unavailable</div>
      )}
    </div>
  );
}

export function EvaluationPage() {
  const [data, setData] = useState<EvaluationResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const enter = useFirstEnter(Boolean(data && !loading));

  useEffect(() => {
    setLoading(true);
    api
      .getEvaluation()
      .then(setData)
      .catch((e) => setErr(e instanceof ApiError ? e.message : "Failed to load evaluation results."))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-3.5">
      <div className="flex items-center gap-2">
        <FlaskConical className="w-5 h-5 text-brand shrink-0" />
        <div>
          <h1 className="ss-page-title">ML Evaluation</h1>
          <p className="text-xs text-muted">Benchmark tables and 300 dpi paper charts.</p>
        </div>
      </div>

      {err && <div className="text-xs text-bad bg-bad-bg border border-bad/25 rounded-ctl p-3">{err}</div>}

      {loading ? (
        <SkeletonCards count={4} lines={2} />
      ) : (
        data && (
          <div style={enter.cardStyle(0)} className={`space-y-3.5 ${enter.cardClass}`}>
            <div className="ss-card bg-warn-bg border-warn/25 text-xs text-warn flex items-start gap-2">
              <Info className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{data.disclaimer}</span>
            </div>

            <DataTable title="Forecast Metrics" rows={data.tables.forecast_metrics} />
            <DataTable title="Waste Metrics" rows={data.tables.waste_metrics} />
            <DataTable title="Cold-Start Curve (14 / 30 / 60 days)" rows={data.tables.cold_start} />
            <DataTable title="Order Policy Simulation" rows={data.tables.order_simulation} />

            {data.charts.map((c) => (
              <AuthChart key={c.name} url={c.url} title={c.title} />
            ))}

            {data.results_markdown && (
              <div className="ss-card">
                <div className="ss-card-title mb-1.5">RESULTS.md</div>
                <pre className="text-[11px] text-muted whitespace-pre-wrap font-sans">{data.results_markdown}</pre>
              </div>
            )}
          </div>
        )
      )}
    </div>
  );
}
