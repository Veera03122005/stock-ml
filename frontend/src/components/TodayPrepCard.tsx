import React, { useEffect, useState } from "react";
import { AlertTriangle, Calendar, CloudRain, Loader2, Printer, Sun, Utensils } from "lucide-react";
import { api, ApiError } from "../api/client";
import { formatQty } from "../lib/format";
import type { PrepPlanResponse } from "../types";

export function TodayPrepCard({ rid }: { rid: number | null }) {
  const [plan, setPlan] = useState<PrepPlanResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!rid) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setErr(null);
    setPlan(null);
    api
      .getPrepPlan(rid)
      .then((res) => {
        if (!cancelled) setPlan(res);
      })
      .catch((e) => {
        if (!cancelled) setErr(e instanceof ApiError ? e.message : "Could not load today's prep plan.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [rid]);

  if (!rid) return null;

  const badge = (model: string) => {
    if (model === "xgb_pooled") {
      return <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">XGBoost</span>;
    }
    if (model === "ma7") {
      return <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-sky-100 text-sky-800">7-day avg</span>;
    }
    return <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">Warmup</span>;
  };

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-3.5 space-y-2.5 print:border-0 print:p-0">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Utensils className="w-4 h-4 text-emerald-700" />
          <div>
            <h2 className="text-sm font-bold text-slate-900">Today&apos;s Prep Plan</h2>
            <p className="text-[11px] text-slate-500">{plan ? plan.date : "Loading..."}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => window.print()}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50 print:hidden"
        >
          <Printer className="w-3.5 h-3.5" />
          Print
        </button>
      </div>

      {err && <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-2">{err}</div>}

      {loading ? (
        <div className="space-y-2" aria-busy="true">
          <div className="flex items-center gap-2 text-xs text-slate-500 py-1">
            <Loader2 className="w-3.5 h-3.5 animate-spin text-emerald-600 shrink-0" />
            <span>Loading today&apos;s prep plan...</span>
          </div>
          {[0, 1].map((k) => (
            <div key={k} className="rounded-xl border border-slate-200 bg-slate-50/40 p-2.5 space-y-2 animate-pulse">
              <div className="h-3.5 w-28 bg-slate-200 rounded" />
              <div className="grid grid-cols-3 gap-1.5">
                <div className="h-9 bg-slate-200/70 rounded-lg" />
                <div className="h-9 bg-slate-200/70 rounded-lg" />
                <div className="h-9 bg-slate-200/70 rounded-lg" />
              </div>
            </div>
          ))}
        </div>
      ) : (
        plan && (
        <>
          <div className="flex flex-wrap gap-1.5 text-[11px]">
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">
              {plan.weather.heavy_rain ? <CloudRain className="w-3 h-3 text-sky-600" /> : <Sun className="w-3 h-3 text-amber-500" />}
              {plan.weather.temp_max !== null ? `${plan.weather.temp_max}°C · ${plan.weather.precipitation ?? 0} mm` : "Weather unavailable"}
            </span>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">
              <Calendar className="w-3 h-3 text-emerald-600" />
              {plan.holiday.is_holiday && plan.holiday.name
                ? plan.holiday.name
                : plan.holiday.days_to_next_holiday !== null
                ? `Next holiday in ${plan.holiday.days_to_next_holiday}d`
                : "No upcoming holiday"}
            </span>
          </div>

          {plan.items.length === 0 ? (
            <div className="text-xs text-slate-500">No active items configured yet.</div>
          ) : (
            <div className="space-y-2">
              {plan.items.map((it) => {
                const deliveryPending = Boolean(it.delivery_not_entered);
                const hasShortfall = !deliveryPending && it.shortfall !== null && it.shortfall > 0;
                return (
                  <div
                    key={it.item_id}
                    className={`rounded-xl border p-2.5 space-y-1 ${
                      hasShortfall ? "border-rose-300 bg-rose-50/40" : "border-slate-200 bg-slate-50/40"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-slate-900">
                        {it.item_name} <span className="font-normal text-slate-500">({it.unit})</span>
                      </span>
                      {badge(it.model)}
                    </div>

                    {it.prep_qty === null ? (
                      <div className="text-xs text-slate-600">{it.message || "Not enough data yet"}</div>
                    ) : (
                      <>
                        <div className="grid grid-cols-3 gap-1.5 text-center">
                          <div className="rounded-lg bg-white border border-slate-200 px-1.5 py-1">
                            <div className="text-[10px] text-slate-500">Prep qty</div>
                            <div className="text-xs font-bold text-slate-900">
                              {formatQty(it.prep_qty, it.unit)} {it.unit}
                            </div>
                          </div>
                          <div className="rounded-lg bg-white border border-slate-200 px-1.5 py-1">
                            <div className="text-[10px] text-slate-500">Usable stock</div>
                            <div className="text-xs font-bold text-slate-700">
                              {formatQty(it.usable_stock, it.unit)} {it.unit}
                            </div>
                          </div>
                          {deliveryPending ? (
                            <div className="rounded-lg border border-slate-200 bg-slate-100 text-slate-700 px-1.5 py-1 flex flex-col justify-center">
                              <div className="text-[10px] text-slate-500">Status</div>
                              <div className="text-[10px] font-semibold leading-tight">
                                {it.shortfall_message || "Delivery not entered yet"}
                              </div>
                            </div>
                          ) : (
                            <div
                              className={`rounded-lg border px-1.5 py-1 ${
                                hasShortfall
                                  ? "bg-rose-100/70 border-rose-300 text-rose-800"
                                  : "bg-emerald-50 border-emerald-200 text-emerald-800"
                              }`}
                            >
                              <div className="text-[10px]">Shortfall</div>
                              <div className="text-xs font-bold">
                                {formatQty(it.shortfall, it.unit)} {it.unit}
                              </div>
                            </div>
                          )}
                        </div>

                        <div className="text-[11px] text-slate-600">{it.reason}</div>
                        {hasShortfall && (
                          <div className="text-[11px] font-semibold text-rose-700 flex items-center gap-1">
                            <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                            Order or move stock now
                          </div>
                        )}
                      </>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </>
      )
      )}
    </section>
  );
}
