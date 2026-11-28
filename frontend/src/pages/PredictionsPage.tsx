import React, { useEffect, useState } from "react";
import { Calendar, CloudRain, Info, Loader2, Sun } from "lucide-react";
import { api, ApiError } from "../api/client";
import { TodayPrepCard } from "../components/TodayPrepCard";
import { useAuth } from "../context/AuthContext";
import { formatQty } from "../lib/format";
import type { PredictionsResponse } from "../types";

function tomorrowIso() {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  return d.toISOString().slice(0, 10);
}

export function PredictionsPage() {
  const { selectedRid } = useAuth();
  const [targetDate, setTargetDate] = useState(tomorrowIso);
  const [data, setData] = useState<PredictionsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedRid) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setErr(null);
    setData(null);
    api
      .getPredictions(selectedRid, targetDate)
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((e) => {
        if (!cancelled) setErr(e instanceof ApiError ? e.message : "Failed to load predictions.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedRid, targetDate]);

  const modelBadge = (model: string) => {
    if (model === "xgb_pooled") {
      return <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">XGBoost</span>;
    }
    if (model === "ma7") {
      return <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-sky-100 text-sky-800">7-day avg</span>;
    }
    return <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">Not enough data</span>;
  };

  return (
    <div className="space-y-3">
      <TodayPrepCard rid={selectedRid} />

      <div className="flex items-center justify-between gap-2 print:hidden">
        <div>
          <h1 className="text-lg font-bold text-slate-900">ML Predictions</h1>
          <p className="text-xs text-slate-500">Tomorrow&apos;s demand &amp; waste forecast per item.</p>
        </div>
        <input
          type="date"
          value={targetDate}
          onChange={(e) => setTargetDate(e.target.value)}
          className="rounded-xl border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
        />
      </div>

      {err && <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-3">{err}</div>}

      {loading ? (
        <div className="space-y-2.5" aria-busy="true">
          <div className="rounded-2xl border border-slate-200 bg-white p-4 flex items-center gap-2 text-xs text-slate-600">
            <Loader2 className="w-4 h-4 animate-spin text-emerald-600 shrink-0" />
            <span>Loading predictions...</span>
          </div>
          {[0, 1, 2].map((k) => (
            <div key={k} className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-2 animate-pulse">
              <div className="flex justify-between">
                <div className="h-4 w-28 bg-slate-200 rounded" />
                <div className="h-4 w-16 bg-slate-200 rounded-full" />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div className="h-12 bg-slate-100 rounded-xl" />
                <div className="h-12 bg-slate-100 rounded-xl" />
              </div>
            </div>
          ))}
        </div>
      ) : (
        data && (
        <>
          {data.has_pending_today && (
            <div className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-xl p-2.5 flex items-center gap-2">
              <Info className="w-4 h-4 shrink-0" />
              <span>Today&apos;s unapproved entries are marked pending and included in estimates.</span>
            </div>
          )}

          {/* Weather & Holiday chips */}
          <div className="flex flex-wrap gap-2">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 text-xs font-medium">
              {data.weather.heavy_rain ? <CloudRain className="w-3.5 h-3.5 text-sky-600" /> : <Sun className="w-3.5 h-3.5 text-amber-500" />}
              {data.weather.temp_max !== null ? `${data.weather.temp_max}°C · ${data.weather.precipitation ?? 0} mm` : "Weather unavailable"}
            </span>
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 text-xs font-medium">
              <Calendar className="w-3.5 h-3.5 text-emerald-600" />
              {data.holiday.is_holiday
                ? `${data.holiday.name} (${data.holiday.type})${data.holiday.verified ? "" : " · unverified"}`
                : data.holiday.days_to_next_holiday !== null
                ? `Next holiday in ${data.holiday.days_to_next_holiday}d`
                : "No upcoming holiday"}
            </span>
          </div>

          <div className="space-y-2.5">
            {data.predictions.length === 0 ? (
              <div className="bg-white border border-slate-200 rounded-2xl p-4 text-xs text-slate-500">
                No active items found. Add items first to generate predictions.
              </div>
            ) : (
              data.predictions.map((p) => (
                <div key={p.item_id} className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <div className="font-semibold text-sm text-slate-900">
                      {p.item_name} <span className="text-xs font-normal text-slate-500">({p.unit})</span>
                    </div>
                    {modelBadge(p.model)}
                  </div>

                  {p.model === "none" ? (
                    <div className="text-xs text-slate-500 bg-slate-50 rounded-xl p-2.5">
                      {p.message || "Not enough data yet"} ({p.approved_days}/7 approved days)
                    </div>
                  ) : (
                    <>
                      <div className="grid grid-cols-2 gap-2">
                        <div className="bg-slate-50 rounded-xl p-2.5">
                          <div className="text-[11px] text-slate-500">Forecast consumption</div>
                          <div className="text-base font-bold text-slate-900">
                            {formatQty(p.predicted_consumption, p.unit)} {p.unit}
                          </div>
                        </div>
                        <div className="bg-slate-50 rounded-xl p-2.5">
                          <div className="text-[11px] text-slate-500">Predicted waste</div>
                          <div className="text-base font-bold text-amber-700">
                            {formatQty(p.predicted_waste, p.unit)} {p.unit}
                          </div>
                        </div>
                      </div>
                      {p.prep_less_text && (
                        <div className="text-xs font-medium text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-xl px-3 py-2">
                          {p.prep_less_text}
                        </div>
                      )}
                    </>
                  )}
                </div>
              ))
            )}
          </div>
        </>
      )
      )}
    </div>
  );
}
