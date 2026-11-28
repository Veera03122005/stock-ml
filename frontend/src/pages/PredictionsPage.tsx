import React, { useEffect, useState } from "react";
import { Calendar, CloudRain, Info, Sparkles, Sun } from "lucide-react";
import { api, ApiError } from "../api/client";
import { Badge } from "../components/Badge";
import { CountUp } from "../components/CountUp";
import { EmptyState } from "../components/EmptyState";
import { SkeletonCards } from "../components/Skeleton";
import { TodayPrepCard } from "../components/TodayPrepCard";
import { useAuth } from "../context/AuthContext";
import { formatQty } from "../lib/format";
import { useFirstEnter } from "../lib/motion";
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
  const enter = useFirstEnter(Boolean(data && !loading));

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
    if (model === "xgb_pooled") return <Badge tone="brand">XGBoost</Badge>;
    if (model === "ma7") return <Badge tone="info">7-day avg</Badge>;
    return <Badge tone="warn">Warmup</Badge>;
  };

  return (
    <div className="space-y-3.5">
      <TodayPrepCard rid={selectedRid} />

      <div className="flex items-center justify-between gap-2 print:hidden">
        <div>
          <h1 className="ss-page-title">ML Predictions</h1>
          <p className="text-xs text-muted">Tomorrow&apos;s demand &amp; waste forecast per item.</p>
        </div>
        <input
          type="date"
          value={targetDate}
          onChange={(e) => {
            setErr(null);
            setTargetDate(e.target.value);
          }}
          className="ss-input min-h-[38px] px-2.5 py-1 text-xs"
        />
      </div>

      {err && <div className="text-xs text-bad bg-bad-bg border border-bad/25 rounded-ctl p-3">{err}</div>}

      {loading ? (
        <SkeletonCards count={3} lines={2} />
      ) : (
        data && (
          <>
            {data.has_pending_today && (
              <div className="text-xs text-warn bg-warn-bg border border-warn/25 rounded-ctl p-2.5 flex items-center gap-2">
                <Info className="w-4 h-4 shrink-0" />
                <span>Today&apos;s unapproved entries are marked pending and included in estimates.</span>
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-pill bg-card border border-line text-text text-xs font-medium">
                {data.weather.heavy_rain ? (
                  <CloudRain className="w-3.5 h-3.5 text-info" />
                ) : (
                  <Sun className="w-3.5 h-3.5 text-warn" />
                )}
                {data.weather.temp_max !== null
                  ? `${data.weather.temp_max}°C · ${data.weather.precipitation ?? 0} mm`
                  : "Weather unavailable"}
              </span>
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-pill bg-card border border-line text-text text-xs font-medium">
                <Calendar className="w-3.5 h-3.5 text-brand" />
                {data.holiday.is_holiday
                  ? `${data.holiday.name} (${data.holiday.type})${data.holiday.verified ? "" : " · unverified"}`
                  : data.holiday.days_to_next_holiday !== null
                  ? `Next holiday in ${data.holiday.days_to_next_holiday}d`
                  : "No upcoming holiday"}
              </span>
            </div>

            <div className="space-y-2.5">
              {data.predictions.length === 0 ? (
                <EmptyState
                  icon={<Sparkles className="w-4 h-4" />}
                  message="No active items found. Add items first to generate predictions."
                />
              ) : (
                data.predictions.map((p, idx) => (
                  <div
                    key={p.item_id}
                    style={enter.cardStyle(idx)}
                    className={`ss-card space-y-2.5 ${enter.cardClass}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="ss-card-title">
                        {p.item_name} <span className="ss-unit">({p.unit})</span>
                      </div>
                      {modelBadge(p.model)}
                    </div>

                    {p.model === "none" ? (
                      <div className="text-xs text-muted bg-bg border border-line rounded-ctl p-2.5">
                        Not enough history yet: SmartStock needs 7 days of approved entries ({Math.min(7, p.approved_days)} of 7)
                      </div>
                    ) : (
                      <>
                        <div className="grid grid-cols-2 gap-2">
                          <div className="bg-bg border border-line rounded-ctl p-2.5">
                            <div className="ss-label">Forecast consumption</div>
                            <div className="ss-key-number mt-0.5">
                              <CountUp
                                value={p.predicted_consumption ?? 0}
                                format={(v) => formatQty(v, p.unit)}
                              />{" "}
                              <span className="ss-unit">{p.unit}</span>
                            </div>
                          </div>
                          <div className="bg-bg border border-line rounded-ctl p-2.5">
                            <div className="ss-label">Predicted waste</div>
                            <div className="ss-key-number text-warn mt-0.5">
                              <CountUp
                                value={p.predicted_waste ?? 0}
                                format={(v) => formatQty(v, p.unit)}
                              />{" "}
                              <span className="ss-unit">{p.unit}</span>
                            </div>
                          </div>
                        </div>
                        {p.prep_less_text && (
                          <div className="text-xs font-medium text-brand bg-brand-soft border border-brand/25 rounded-ctl px-3 py-2">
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
