import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, FileSpreadsheet, Lock, Save } from "lucide-react";
import { api, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { formatQty } from "../lib/format";
import type { DailyEntry, EntryWarning, ItemMeta } from "../types";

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
  const { selectedRid, user } = useAuth();
  const [entryDate, setEntryDate] = useState(localTodayIso);
  const [restaurantToday, setRestaurantToday] = useState(localTodayIso);
  const [rows, setRows] = useState<DraftRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [serverWarnings, setServerWarnings] = useState<EntryWarning[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isStaffReadOnlyDate = user?.role === "staff" && entryDate !== restaurantToday;

  const loadDay = async () => {
    if (!selectedRid) return;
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

  useEffect(() => {
    void loadDay();
  }, [selectedRid, entryDate]);

  const updateField = (itemId: number, field: "opening" | "delivered" | "closing" | "wasted", val: string) => {
    if (isStaffReadOnlyDate) return;
    setRows((prev) =>
      prev.map((r) => (r.item_id === itemId ? { ...r, [field]: val, inline_error: undefined } : r)),
    );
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
      return;
    }
    setError(null);
    setMessage(null);
    setServerWarnings([]);

    const editable = rows.filter((r) => r.status !== "approved");
    if (editable.length === 0) {
      setMessage("All items for this date are already approved.");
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
      return;
    }

    const readyRows = editable.filter((r) => r.closing.trim() !== "");
    if (readyRows.length === 0) {
      setError("Enter closing quantity for at least one item before saving.");
      return;
    }

    const negativeRows = readyRows.filter(
      (r) => num(r.opening) + num(r.delivered) - num(r.closing) - num(r.wasted) < 0,
    );
    if (negativeRows.length > 0) {
      setError(`Not saved — negative consumption for: ${negativeRows.map((r) => r.name).join(", ")}.`);
      return;
    }

    const payload = readyRows.map((r) => ({
      item_id: r.item_id,
      opening: num(r.opening),
      delivered: num(r.delivered),
      closing: num(r.closing),
      wasted: num(r.wasted),
    }));

    setSaving(true);
    try {
      const res = await api.saveEntries(selectedRid, entryDate, payload);
      setServerWarnings(res.warnings || []);
      setMessage(`Saved ${res.entries.length} item entries for ${entryDate}.`);
      await loadDay();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save entries.");
    } finally {
      setSaving(false);
    }
  };

  if (!selectedRid) {
    return <div className="text-sm text-slate-600 p-3">Select or create a restaurant first.</div>;
  }

  return (
    <form onSubmit={handleSaveAll} className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-bold text-slate-900">Daily Stock Entry</h1>
          <p className="text-xs text-slate-500">Enter closing weights &amp; waste; consumption calculates live.</p>
        </div>
        <div className="flex items-center gap-1.5">
          <Link
            to="/imports"
            className="inline-flex items-center gap-1 rounded-xl border border-emerald-300 bg-emerald-50 px-2.5 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
          >
            <FileSpreadsheet className="w-3.5 h-3.5" />
            Upload sheet
          </Link>
          <input
            type="date"
            value={entryDate}
            onChange={(e) => setEntryDate(e.target.value)}
            className="rounded-xl border border-slate-300 px-2.5 py-1.5 text-xs font-medium bg-white"
          />
        </div>
      </div>

      {isStaffReadOnlyDate && (
        <div className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-xl p-3 flex items-center gap-2">
          <Lock className="w-4 h-4 shrink-0" />
          <span>Only today can be edited. Viewing {entryDate} in read-only mode.</span>
        </div>
      )}

      {error && <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-3">{error}</div>}
      {message && (
        <div className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-xl p-3 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{message}</span>
        </div>
      )}
      {serverWarnings.length > 0 && (
        <div className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-xl p-3 space-y-1">
          {serverWarnings.map((w, i) => (
            <div key={i} className="flex items-center gap-1.5">
              <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
              <span>{w.message}</span>
            </div>
          ))}
        </div>
      )}

      {loading ? (
        <div className="text-xs text-slate-500 py-8 text-center">Loading items...</div>
      ) : rows.length === 0 ? (
        <div className="text-xs text-slate-500 bg-white border border-slate-200 rounded-2xl p-4">
          No active items in this restaurant yet. Ask the Owner to add items first.
        </div>
      ) : (
        <div className="space-y-3">
          {rows.map((r) => {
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
                className={`rounded-2xl border p-3.5 bg-white space-y-2.5 ${
                  negConsumption || r.inline_error ? "border-rose-300 bg-rose-50/30" : "border-slate-200"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <div className="font-semibold text-sm text-slate-900">
                      {r.name} <span className="text-xs text-slate-500 font-normal">({r.unit})</span>
                    </div>
                    {r.yesterday_closing !== null && (
                      <div className="text-[11px] text-slate-500">
                        Yesterday closing: {formatQty(r.yesterday_closing, r.unit)} {r.unit}
                      </div>
                    )}
                  </div>
                  {r.status ? (
                    <span
                      className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${
                        r.status === "approved"
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-amber-100 text-amber-800"
                      }`}
                    >
                      {r.status}
                    </span>
                  ) : (
                    <span className="text-[10px] font-semibold uppercase px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">
                      new
                    </span>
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
                  ).map(([field, label, placeholder]) => (
                    <label key={field} className="block">
                      <span className="text-[11px] font-medium text-slate-600">{label}</span>
                      <input
                        type="number"
                        step="0.1"
                        min="0"
                        placeholder={placeholder}
                        disabled={locked}
                        readOnly={locked}
                        value={r[field]}
                        onChange={(e) => updateField(r.item_id, field, e.target.value)}
                        className={`mt-0.5 w-full rounded-lg border px-2.5 py-1.5 text-sm disabled:bg-slate-100 ${
                          field === "closing" && r.inline_error ? "border-rose-400" : "border-slate-300"
                        }`}
                      />
                    </label>
                  ))}
                </div>

                <div className="flex items-center justify-between pt-1 border-t border-slate-100 text-xs">
                  <span className="text-slate-500">Live consumption</span>
                  <span
                    className={`font-bold ${
                      consumption === null
                        ? "text-slate-400"
                        : negConsumption
                        ? "text-rose-700"
                        : "text-slate-900"
                    }`}
                  >
                    {consumption === null ? "—" : `${formatQty(consumption, r.unit)} ${r.unit}`}
                  </span>
                </div>

                {r.inline_error && (
                  <div className="text-[11px] text-rose-700 flex items-center gap-1 font-medium">
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                    {r.inline_error}
                  </div>
                )}
                {negConsumption && (
                  <div className="text-[11px] text-rose-700 flex items-center gap-1">
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                    Consumption cannot be negative. Check closing or delivered.
                  </div>
                )}
                {mismatch && !negConsumption && !r.inline_error && (
                  <div className="text-[11px] text-amber-700 flex items-center gap-1">
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                    Opening differs &gt;5% from yesterday&apos;s closing ({formatQty(r.yesterday_closing, r.unit)}).
                  </div>
                )}
              </div>
            );
          })}

          {!isStaffReadOnlyDate && (
            <button
              type="submit"
              disabled={saving}
              className="w-full py-3 rounded-xl bg-emerald-600 text-white font-semibold text-sm flex items-center justify-center gap-2 hover:bg-emerald-700 disabled:opacity-60"
            >
              <Save className="w-4 h-4" />
              {saving ? "Saving..." : "Save Day"}
            </button>
          )}
        </div>
      )}
    </form>
  );
}
