import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ClipboardList, FileSpreadsheet, Lock, Save, Scale, X } from "lucide-react";
import { api, ApiError } from "../api/client";
import { ActionButton } from "../components/ActionButton";
import { Badge } from "../components/Badge";
import { EmptyState } from "../components/EmptyState";
import { SkeletonCards } from "../components/Skeleton";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { formatQty } from "../lib/format";
import { useFirstEnter } from "../lib/motion";
import type { DailyEntry, EntryWarning, ItemMeta, ScaleReading } from "../types";

interface DraftRow {
  item_id: number;
  name: string;
  unit: string;
  yesterday_closing: number | null;
  initial_opening: string;
  opening: string;
  delivered: string;
  closing: string;
  wasted: string;
  openingSource: "manual" | "scale";
  openingReadingId?: number | null;
  closingSource: "manual" | "scale";
  closingReadingId?: number | null;
  had_existing: boolean;
  status?: "submitted" | "approved";
  inline_error?: string;
}

function localTodayIso() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function DailyEntryPage() {
  const { selectedRid, selectedRestaurant, user } = useAuth();
  const { showToast } = useToast();
  const [entryDate, setEntryDate] = useState(localTodayIso);
  const [restaurantToday, setRestaurantToday] = useState(localTodayIso);
  const [rows, setRows] = useState<DraftRow[]>([]);
  const [scaleReadings, setScaleReadings] = useState<ScaleReading[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saveTick, setSaveTick] = useState(0);
  const [shakeTick, setShakeTick] = useState(0);
  const [serverWarnings, setServerWarnings] = useState<EntryWarning[]>([]);
  const [error, setError] = useState<string | null>(null);
  const enter = useFirstEnter(!loading && rows.length > 0);

  const isStaffReadOnlyDate = user?.role === "staff" && entryDate !== restaurantToday;

  const loadDay = async () => {
    if (!selectedRid) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    setServerWarnings([]);
    try {
      const res = await api.listEntries(selectedRid, { date: entryDate });
      if (res.today) {
        setRestaurantToday(res.today);
      }
      const byItem = new Map<number, DailyEntry>();
      for (const e of res.entries) byItem.set(e.item_id, e);

      const drafts: DraftRow[] = res.items_meta.map((m: ItemMeta) => {
        const existing = byItem.get(m.item_id);
        const yClose = m.yesterday_closing;
        const initOpen = existing ? String(existing.opening) : yClose !== null ? String(yClose) : "";
        return {
          item_id: m.item_id,
          name: m.name,
          unit: m.unit,
          yesterday_closing: yClose,
          initial_opening: initOpen,
          opening: initOpen,
          delivered: existing ? String(existing.delivered) : "",
          closing: existing ? String(existing.closing) : "",
          wasted: existing ? String(existing.wasted) : "",
          openingSource: existing?.opening_source || "manual",
          openingReadingId: existing?.opening_reading_id ?? null,
          closingSource: existing?.closing_source || "manual",
          closingReadingId: existing?.closing_reading_id ?? null,
          had_existing: Boolean(existing),
          status: existing?.status,
        };
      });
      setRows(drafts);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load items for entry.");
    } finally {
      setLoading(false);
    }
  };

  const isSensorRestaurant = selectedRestaurant?.entry_mode === "sensor";

  const fetchPendingReadings = async () => {
    if (!selectedRid || !isSensorRestaurant) {
      setScaleReadings([]);
      return;
    }
    try {
      const res = await api.listScaleReadings(selectedRid, { date: entryDate, status: "pending" });
      setScaleReadings(res.readings);
    } catch {
      // Keep UI responsive if polling fails transiently
    }
  };

  useEffect(() => {
    void loadDay();
  }, [selectedRid, entryDate]);

  useEffect(() => {
    if (!selectedRid || !isSensorRestaurant) {
      setScaleReadings([]);
      return;
    }
    void fetchPendingReadings();
    const timer = setInterval(() => {
      void fetchPendingReadings();
    }, 5000);
    return () => clearInterval(timer);
  }, [selectedRid, entryDate, isSensorRestaurant]);

  const updateField = (itemId: number, field: "opening" | "delivered" | "closing" | "wasted", val: string) => {
    if (isStaffReadOnlyDate) return;
    setRows((prev) =>
      prev.map((r) => {
        if (r.item_id !== itemId) return r;
        const patch: Partial<DraftRow> = { [field]: val, inline_error: undefined };
        if (field === "opening") {
          patch.openingSource = "manual";
          patch.openingReadingId = null;
        } else if (field === "closing") {
          patch.closingSource = "manual";
          patch.closingReadingId = null;
        }
        return { ...r, ...patch };
      }),
    );
  };

  const applyScaleReading = (sr: ScaleReading) => {
    if (isStaffReadOnlyDate) return;
    const valStr = sr.weight_kg.toFixed(2);
    setRows((prev) =>
      prev.map((r) => {
        if (r.item_id !== sr.item_id || r.status === "approved") return r;
        if (sr.field === "opening") {
          return {
            ...r,
            opening: valStr,
            openingSource: "scale",
            openingReadingId: sr.id,
            inline_error: undefined,
          };
        }
        return {
          ...r,
          closing: valStr,
          closingSource: "scale",
          closingReadingId: sr.id,
          inline_error: undefined,
        };
      }),
    );
  };

  const handleDismissReading = async (sr: ScaleReading) => {
    if (!selectedRid) return;
    try {
      await api.dismissScaleReading(selectedRid, sr.id);
      setScaleReadings((prev) => prev.filter((x) => x.id !== sr.id));
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Could not dismiss reading", "bad");
    }
  };

  const formatReadingTime = (isoStr: string | null) => {
    if (!isoStr) return "";
    const dt = new Date(isoStr);
    if (Number.isNaN(dt.getTime())) return "";
    return dt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
  };

  const num = (v: string) => {
    const n = parseFloat(v);
    return Number.isFinite(n) ? n : 0;
  };

  const isRowTouchedWithoutClosing = (r: DraftRow) => {
    if (r.status === "approved" || r.closing.trim() !== "") return false;
    return (
      r.delivered.trim() !== "" ||
      r.wasted.trim() !== "" ||
      r.opening.trim() !== r.initial_opening.trim() ||
      r.had_existing
    );
  };

  const handleSaveAll = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedRid) return;
    if (isStaffReadOnlyDate) {
      setError("Only today can be edited.");
      setShakeTick((k) => k + 1);
      return;
    }
    setError(null);
    setServerWarnings([]);

    const editable = rows.filter((r) => r.status !== "approved");
    if (editable.length === 0) {
      showToast("All items for this date are already approved.", "info");
      return;
    }

    const missingIds = new Set(editable.filter(isRowTouchedWithoutClosing).map((r) => r.item_id));
    const missingRows = editable.filter((r) => missingIds.has(r.item_id));
    setRows((prev) =>
      prev.map((r) =>
        missingIds.has(r.item_id)
          ? { ...r, inline_error: "Enter closing" }
          : { ...r, inline_error: undefined },
      ),
    );

    if (missingRows.length > 0) {
      const missingNames = missingRows.map((r) => r.name).join(", ");
      setError(`Not saved — enter closing for: ${missingNames}.`);
      setShakeTick((k) => k + 1);
      return;
    }

    const readyRows = editable.filter((r) => r.closing.trim() !== "");
    if (readyRows.length === 0) {
      setError("Enter closing quantity for at least one item before saving.");
      setShakeTick((k) => k + 1);
      return;
    }

    const negativeRows = readyRows.filter(
      (r) => num(r.opening) + num(r.delivered) - num(r.closing) - num(r.wasted) < 0,
    );
    if (negativeRows.length > 0) {
      setError(`Not saved — negative consumption for: ${negativeRows.map((r) => r.name).join(", ")}.`);
      setShakeTick((k) => k + 1);
      return;
    }

    const payload = readyRows.map((r) => ({
      item_id: r.item_id,
      opening: num(r.opening),
      delivered: num(r.delivered),
      closing: num(r.closing),
      wasted: num(r.wasted),
      opening_source: r.openingSource,
      opening_reading_id: r.openingReadingId ?? null,
      closing_source: r.closingSource,
      closing_reading_id: r.closingReadingId ?? null,
    }));

    setSaving(true);
    try {
      const res = await api.saveEntries(selectedRid, entryDate, payload);
      setServerWarnings(res.warnings || []);
      const okMsg = `Saved ${res.entries.length} item entries for ${entryDate}.`;
      setSaveTick((k) => k + 1);
      showToast(okMsg, "ok");
      await loadDay();
      await fetchPendingReadings();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save entries.");
      setShakeTick((k) => k + 1);
    } finally {
      setSaving(false);
    }
  };

  if (!selectedRid) {
    return <EmptyState icon={<ClipboardList className="w-4 h-4" />} message="Select or create a restaurant first." />;
  }

  return (
    <form onSubmit={handleSaveAll} className="space-y-3.5">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h1 className="ss-page-title">Daily Stock Entry</h1>
          <p className="text-xs text-muted">Enter closing weights &amp; waste; consumption calculates live.</p>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          <Link
            to="/imports"
            className="ss-btn ss-btn-secondary min-h-[38px] px-2.5 text-xs bg-brand-soft border-brand/25 text-brand"
          >
            <FileSpreadsheet className="w-3.5 h-3.5" />
            Upload
          </Link>
          <input
            type="date"
            value={entryDate}
            onChange={(e) => {
              setError(null);
              setServerWarnings([]);
              setEntryDate(e.target.value);
            }}
            className="ss-input min-h-[38px] px-2.5 py-1 text-xs font-medium"
          />
        </div>
      </div>

      {isStaffReadOnlyDate && (
        <div className="text-xs text-warn bg-warn-bg border border-warn/25 rounded-ctl p-3 flex items-center gap-2">
          <Lock className="w-4 h-4 shrink-0" />
          <span>Only today can be edited. Viewing {entryDate} in read-only mode.</span>
        </div>
      )}

      {error && (
        <div className="text-xs text-bad bg-bad-bg border border-bad/25 rounded-ctl p-3 flex items-center gap-2 ss-shake">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}
      {serverWarnings.length > 0 && (
        <div className="text-xs text-warn bg-warn-bg border border-warn/25 rounded-ctl p-3 space-y-1">
          {serverWarnings.map((w, i) => (
            <div key={i} className="flex items-center gap-1.5">
              <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
              <span>{w.message}</span>
            </div>
          ))}
        </div>
      )}

      {loading ? (
        <SkeletonCards count={4} lines={2} />
      ) : rows.length === 0 ? (
        <EmptyState
          icon={<ClipboardList className="w-4 h-4" />}
          message="No active items in this restaurant yet. Ask the Owner to add items first."
        />
      ) : (
        <div className="space-y-3">
          {rows.map((r, idx) => {
            const hasClosing = r.closing.trim() !== "";
            const opening = num(r.opening);
            const delivered = num(r.delivered);
            const closing = num(r.closing);
            const wasted = num(r.wasted);
            const consumption = hasClosing ? Number((opening + delivered - closing - wasted).toFixed(2)) : null;
            const negConsumption = consumption !== null && consumption < 0;
            const mismatch =
              r.opening.trim() !== "" &&
              r.yesterday_closing !== null &&
              r.yesterday_closing > 0 &&
              Math.abs(opening - r.yesterday_closing) / r.yesterday_closing > 0.05;
            const locked = r.status === "approved" || isStaffReadOnlyDate;

            return (
              <div
                key={r.item_id}
                style={enter.cardStyle(idx)}
                className={`ss-card space-y-2.5 ${enter.cardClass} ${
                  negConsumption || r.inline_error ? "border-bad/50 ss-shake" : ""
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <div className="ss-card-title">
                      {r.name} <span className="ss-unit">({r.unit})</span>
                    </div>
                    {r.yesterday_closing !== null && (
                      <div className="text-[11px] text-muted">
                        Yesterday closing: {formatQty(r.yesterday_closing, r.unit)} {r.unit}
                      </div>
                    )}
                  </div>
                  {r.status ? (
                    <Badge tone={r.status === "approved" ? "ok" : "warn"}>{r.status}</Badge>
                  ) : (
                    <Badge tone="info">new</Badge>
                  )}
                </div>

                <div className="grid grid-cols-2 gap-2">
                  {(
                    [
                      ["opening", "Opening", "0"],
                      ["delivered", "Delivered", "0"],
                      ["closing", "Closing", "Enter closing"],
                      ["wasted", "Wasted", "0"],
                    ] as const
                  ).map(([field, label, placeholder]) => {
                    const isFromScale =
                      (field === "opening" && r.openingSource === "scale") ||
                      (field === "closing" && r.closingSource === "scale");
                    return (
                    <label key={field} className="block">
                      <span className="ss-label flex items-center justify-between gap-1">
                        <span>{label}</span>
                        {isFromScale && <Badge tone="info" className="text-[10px] py-0 px-1.5">from scale</Badge>}
                      </span>
                      <input
                        type="number"
                        inputMode="decimal"
                        step="0.1"
                        min="0"
                        placeholder={placeholder}
                        disabled={locked}
                        readOnly={locked}
                        value={r[field]}
                        onChange={(e) => updateField(r.item_id, field, e.target.value)}
                        className={`ss-input mt-0.5 w-full ${
                          field === "closing" && r.inline_error ? "border-bad" : ""
                        }`}
                      />
                      {field === "closing" && r.inline_error && (
                        <div className="mt-1 text-[11px] text-bad flex items-center gap-1 font-medium">
                          <AlertTriangle className="w-3 h-3 shrink-0" />
                          {r.inline_error}
                        </div>
                      )}
                    </label>
                    );
                  })}
                </div>

                {isSensorRestaurant && r.unit === "kg" && !locked && (
                  (() => {
                    const itemReadings = (["opening", "closing"] as const)
                      .map((f) => scaleReadings.find((sr) => sr.item_id === r.item_id && sr.field === f))
                      .filter((x): x is ScaleReading => Boolean(x));
                    if (itemReadings.length === 0) return null;
                    return (
                      <div className="space-y-1.5 pt-1">
                        {itemReadings.map((sr) => (
                          <div
                            key={sr.id}
                            className="flex items-center justify-between gap-2 rounded-ctl border border-info/30 bg-info-bg/45 px-2.5 py-1.5 text-[11px]"
                          >
                            <div className="flex items-center gap-1.5 min-w-0 text-text">
                              <Scale className="w-3.5 h-3.5 text-info shrink-0" />
                              <span className="truncate font-medium">
                                Scale · {sr.field === "opening" ? "Opening" : "Closing"} {sr.weight_kg.toFixed(2)} kg ·{" "}
                                {formatReadingTime(sr.measured_at || sr.received_at)} · {sr.device_code || "SCALE"}
                              </span>
                            </div>
                            <div className="flex items-center gap-1 shrink-0">
                              <button
                                type="button"
                                onClick={() => applyScaleReading(sr)}
                                className="px-2 py-0.5 rounded-ctl bg-brand text-on-brand font-semibold text-[11px]"
                              >
                                Use
                              </button>
                              <button
                                type="button"
                                aria-label="Dismiss reading"
                                onClick={() => void handleDismissReading(sr)}
                                className="p-1 rounded-ctl border border-line bg-card text-muted hover:text-text"
                              >
                                <X className="w-3 h-3" />
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    );
                  })()
                )}

                <div className="flex items-center justify-between pt-2 border-t border-line text-xs">
                  <span className="text-muted">Live consumption</span>
                  <span
                    className={`font-semibold tabular-nums ${
                      consumption === null
                        ? "text-muted"
                        : negConsumption
                        ? "text-bad"
                        : "text-text"
                    }`}
                  >
                    {consumption === null ? "—" : `${formatQty(consumption, r.unit)} ${r.unit}`}
                  </span>
                </div>

                {negConsumption && (
                  <div className="text-[11px] text-bad flex items-center gap-1">
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                    Consumption cannot be negative. Check closing or delivered.
                  </div>
                )}
                {mismatch && !negConsumption && !r.inline_error && (
                  <div className="text-[11px] text-warn flex items-center gap-1">
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                    Opening differs &gt;5% from yesterday&apos;s closing ({formatQty(r.yesterday_closing, r.unit)}).
                  </div>
                )}
              </div>
            );
          })}

          {!isStaffReadOnlyDate && (
            <ActionButton
              type="submit"
              loading={saving}
              successTrigger={saveTick}
              successLabel="Saved"
              shakeTrigger={shakeTick}
              icon={<Save className="w-4 h-4" />}
              className="w-full text-sm"
            >
              Save Day
            </ActionButton>
          )}
        </div>
      )}
    </form>
  );
}
