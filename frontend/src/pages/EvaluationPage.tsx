import React, { useEffect, useState } from "react";
import { FlaskConical, Info } from "lucide-react";
import { api, ApiError, getApiBaseUrl, getToken } from "../api/client";
import type { EvaluationResponse } from "../types";

function DataTable({ title, rows }: { title: string; rows: Array<Record<string, string | number>> }) {
  if (!rows || rows.length === 0) {
    return (
      <div className="bg-white border border-slate-200 rounded-2xl p-3.5">
        <div className="text-xs font-bold text-slate-800 mb-1">{title}</div>
        <div className="text-xs text-slate-500">No table data generated yet.</div>
      </div>
    );
  }
  const cols = Object.keys(rows[0]);
  return (
    <div className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-2">
      <div className="text-xs font-bold text-slate-800">{title}</div>
      <div className="overflow-x-auto">
        <table className="w-full text-[11px] text-left">
          <thead>
            <tr className="border-b border-slate-200 text-slate-500">
              {cols.map((c) => (
                <th key={c} className="py-1.5 pr-3 whitespace-nowrap">{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="border-b border-slate-100">
                {cols.map((c) => (
                  <td key={c} className="py-1.5 pr-3 whitespace-nowrap">{String(r[c] ?? "")}</td>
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
    <div className="bg-white border border-slate-200 rounded-2xl p-3 space-y-2">
      <div className="text-xs font-bold text-slate-800">{title}</div>
      {src ? (
        <img src={src} alt={title} className="w-full rounded-xl border border-slate-100" />
      ) : (
        <div className="text-xs text-slate-400 py-4 text-center">Chart image unavailable</div>
      )}
    </div>
  );
}

export function EvaluationPage() {
  const [data, setData] = useState<EvaluationResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    api
      .getEvaluation()
      .then(setData)
      .catch((e) => setErr(e instanceof ApiError ? e.message : "Failed to load evaluation results."));
  }, []);

  return (
    <div className="space-y-3.5">
      <div className="flex items-center gap-2">
        <FlaskConical className="w-5 h-5 text-emerald-600" />
        <div>
          <h1 className="text-lg font-bold text-slate-900">ML Evaluation</h1>
          <p className="text-xs text-slate-500">Benchmark tables and 300 dpi paper charts.</p>
        </div>
      </div>

      {err && <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-3">{err}</div>}

      {data && (
        <>
          <div className="bg-amber-50 border border-amber-200 rounded-2xl p-3 text-xs text-amber-900 flex items-start gap-2">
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
            <div className="bg-white border border-slate-200 rounded-2xl p-3.5">
              <div className="text-xs font-bold text-slate-800 mb-1.5">RESULTS.md</div>
              <pre className="text-[11px] text-slate-700 whitespace-pre-wrap font-sans">{data.results_markdown}</pre>
            </div>
          )}
        </>
      )}
    </div>
  );
}
