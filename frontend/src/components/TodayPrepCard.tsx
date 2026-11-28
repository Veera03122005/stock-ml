import React, { useEffect, useState } from "react";
import { AlertTriangle, Calendar, CloudRain, Printer, Sun, Utensils } from "lucide-react";
import { api, ApiError } from "../api/client";
import { Badge } from "./Badge";
import { CountUp } from "./CountUp";
import { EmptyState } from "./EmptyState";
import { SkeletonCards } from "./Skeleton";
import { formatQty } from "../lib/format";
import { useFirstEnter } from "../lib/motion";
import type { PrepPlanResponse } from "../types";

export function TodayPrepCard({ rid }: { rid: number | null }) {
  const [plan, setPlan] = useState<PrepPlanResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const enter = useFirstEnter(Boolean(plan && !loading));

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
    if (model === "xgb_pooled") return <Badge tone="brand">XGBoost</Badge>;
    if (model === "ma7") return <Badge tone="info">7-day avg</Badge>;
    return <Badge tone="warn">Warmup</Badge>;
  };

  return (
    <section className="ss-card space-y-2.5 print:border-0 print:p-0 print:shadow-none">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Utensils className="w-4 h-4 text-brand shrink-0" />
          <div>
            <h2 className="ss-card-title">Today&apos;s Prep Plan</h2>
            <p className="text-[11px] text-muted">{loading ? "Loading..." : plan?.date || "Unavailable"}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => window.print()}
          className="ss-btn ss-btn-secondary min-h-[34px] px-2.5 text-[11px] print:hidden"
        >
          <Printer className="w-3.5 h-3.5" />
          Print
        </button>
      </div>

      {err && <div className="text-xs text-bad bg-bad-bg border border-bad/25 rounded-ctl p-2.5">{err}</div>}

      {loading ? (
        <SkeletonCards count={2} lines={2} />
      ) : (
        plan && (
          <>
            <div className="flex flex-wrap gap-1.5 text-[11px]">
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-pill bg-bg border border-line text-text">
                {plan.weather.heavy_rain ? (
                  <CloudRain className="w-3 h-3 text-info" />
                ) : (
                  <Sun className="w-3 h-3 text-warn" />
                )}
                {plan.weather.temp_max !== null
                  ? `${plan.weather.temp_max}°C · ${plan.weather.precipitation ?? 0} mm`
                  : "Weather unavailable"}
              </span>
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-pill bg-bg border border-line text-text">
                <Calendar className="w-3 h-3 text-brand" />
                {plan.holiday.is_holiday && plan.holiday.name
                  ? plan.holiday.name
                  : plan.holiday.days_to_next_holiday !== null
                  ? `Next holiday in ${plan.holiday.days_to_next_holiday}d`
                  : "No upcoming holiday"}
              </span>
            </div>

            {plan.items.length === 0 ? (
              <EmptyState icon={<Utensils className="w-4 h-4" />} message="No active items configured yet." />
            ) : (
              <div className="space-y-2">
                {plan.items.map((it, idx) => {
                  const deliveryPending = Boolean(it.delivery_not_entered);
                  const hasShortfall = !deliveryPending && it.shortfall !== null && it.shortfall > 0;
                  return (
                    <div
                      key={it.item_id}
                      style={enter.cardStyle(idx)}
                      className={`rounded-ctl border p-2.5 space-y-2 ${enter.cardClass} ${
                        hasShortfall ? "border-bad/40 bg-bad-bg/40" : "border-line bg-bg/50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[14px] font-semibold text-text">
                          {it.item_name} <span className="ss-unit">({it.unit})</span>
                        </span>
                        <div className="flex items-center gap-1.5">
                          {it.prep_qty !== null && !deliveryPending && (
                            <Badge tone={hasShortfall ? "bad" : "ok"}>{hasShortfall ? "Short" : "OK"}</Badge>
                          )}
                          {badge(it.model)}
                        </div>
                      </div>

                      {it.prep_qty === null ? (
                        <div className="text-xs text-muted">{it.message || "Not enough data yet"}</div>
                      ) : (
                        <>
                          <div className="grid grid-cols-3 gap-1.5 text-center">
                            <div className="rounded-ctl bg-card border border-line px-2 py-1.5">
                              <div className="ss-label text-[11px]">Prep qty</div>
                              <div className="text-sm font-semibold tabular-nums text-text">
                                <CountUp value={it.prep_qty} format={(v) => formatQty(v, it.unit)} />{" "}
                                <span className="ss-unit">{it.unit}</span>
                              </div>
                            </div>
                            <div className="rounded-ctl bg-card border border-line px-2 py-1.5">
                              <div className="ss-label text-[11px]">Usable stock</div>
                              <div className="text-sm font-semibold tabular-nums text-text">
                                <CountUp value={it.usable_stock} format={(v) => formatQty(v, it.unit)} />{" "}
                                <span className="ss-unit">{it.unit}</span>
                              </div>
                            </div>
                            {deliveryPending ? (
                              <div className="rounded-ctl border border-line bg-card text-muted px-2 py-1.5 flex flex-col justify-center">
                                <div className="text-[10px]">Status</div>
                                <div className="text-[10px] font-semibold leading-tight text-text">
                                  {it.shortfall_message || "Delivery not entered yet"}
                                </div>
                              </div>
                            ) : (
                              <div
                                className={`rounded-ctl border px-2 py-1.5 ${
                                  hasShortfall
                                    ? "bg-bad-bg border-bad/30 text-bad"
                                    : "bg-ok-bg border-ok/30 text-ok"
                                }`}
                              >
                                <div className="text-[10px] font-medium">Shortfall</div>
                                <div className="text-sm font-semibold tabular-nums">
                                  <CountUp value={it.shortfall ?? 0} format={(v) => formatQty(v, it.unit)} />{" "}
                                  <span className="text-[11px]">{it.unit}</span>
                                </div>
                              </div>
                            )}
                          </div>

                          <div className="text-[11px] text-muted">{it.reason}</div>
                          {hasShortfall && (
                            <div className="text-[11px] font-semibold text-bad flex items-center gap-1">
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
