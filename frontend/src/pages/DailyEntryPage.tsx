import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, FileSpreadsheet, Save } from "lucide-react";
import { api, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { DailyEntry, EntryWarning, ItemMeta } from "../types";

interface DraftRow {
  item_id: number;
  name: string;
  unit: string;
  yesterday_closing: number | null;
  opening: string;
  delivered: string;
  closing: string;
  wasted: string;
  status?: "submitted" | "approved";
}

export function DailyEntryPage() {
  const { selectedRid } = useAuth();
  const [entryDate, setEntryDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [rows, setRows] = useState<DraftRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [serverWarnings, setServerWarnings] = useState<EntryWarning[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadDay = async () => {
    if (!selectedRid) return;
    setLoading(true);
    setError(null);
    setServerWarnings([]);
    try {
      const res = await api.listEntries(selectedRid, { date: entryDate });
      const byItem = new Map<number, DailyEntry>();
      for (const e of res.entries) byItem.set(e.item_id, e);

      const drafts: DraftRow[] = res.items_meta.map((m: ItemMeta) => {
        const existing = byItem.get(m.item_id);
        const yClose = m.yesterday_closing;
        return {
          item_id: m.item_id,
          name: m.name,
          unit: m.unit,
          yesterday_closing: yClose,
          opening: existing ? String(existing.opening) : yClose !== null ? String(yClose) : "0",
          delivered: existing ? String(existing.delivered) : "0",
          closing: existing ? String(existing.closing) : "0",
          wasted: existing ? String(existing.wasted) : "0",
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
    setRows((prev) => prev.map((r) => (r.item_id === itemId ? { ...r, [field]: val } : r)));
  };

  const num = (v: string) => {
    const n = parseFloat(v);
    return Number.isFinite(n) ? n : 0;
  };

  const handleSaveAll = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedRid) return;
    setError(null);
    setMessage(null);
    setServerWarnings([]);

    const editable = rows.filter((r) => r.status !== "approved");
    if (editable.length === 0) {
      setMessage("All items for this date are already approved.");
      return;
    }

    const payload = editable.map((r) => ({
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
            const opening = num(r.opening);
            const delivered = num(r.delivered);
            const closing = num(r.closing);
            const wasted = num(r.wasted);
            const consumption = Number((opening + delivered - closing - wasted).toFixed(2));
            const negConsumption = consumption < 0;
            const mismatch =
              r.yesterday_closing !== null &&
              r.yesterday_closing > 0 &&
              Math.abs(opening - r.yesterday_closing) / r.yesterday_closing > 0.05;
            const locked = r.status === "approved";

            return (
              <div
                key={r.item_id}
                className={`rounded-2xl border p-3.5 bg-white space-y-2.5 ${
                  negConsumption ? "border-rose-300 bg-rose-50/30" : "border-slate-200"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <div className="font-semibold text-sm text-slate-900">
                      {r.name} <span className="text-xs text-slate-500 font-normal">({r.unit})</span>
                    </div>
                    {r.yesterday_closing !== null && (
                      <div className="text-[11px] text-slate-500">Yesterday closing: {r.yesterday_closing} {r.unit}</div>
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
                      ["opening", "Opening"],
                      ["delivered", "Delivered"],
                      ["closing", "Closing"],
                      ["wasted", "Wasted"],
                    ] as const
                  ).map(([field, label]) => (
                    <label key={field} className="block">
                      <span className="text-[11px] font-medium text-slate-600">{label}</span>
                      <input
                        type="number"
                        step="0.1"
                        min="0"
                        disabled={locked}
                        value={r[field]}
                        onChange={(e) => updateField(r.item_id, field, e.target.value)}
                        className="mt-0.5 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm disabled:bg-slate-100"
                      />
                    </label>
                  ))}
                </div>

                <div className="flex items-center justify-between pt-1 border-t border-slate-100 text-xs">
                  <span className="text-slate-500">Live consumption</span>
                  <span className={`font-bold ${negConsumption ? "text-rose-700" : "text-slate-900"}`}>
                    {consumption} {r.unit}
                  </span>
                </div>

                {negConsumption && (
                  <div className="text-[11px] text-rose-700 flex items-center gap-1">
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                    Consumption cannot be negative. Check closing or delivered.
                  </div>
                )}
                {mismatch && !negConsumption && (
                  <div className="text-[11px] text-amber-700 flex items-center gap-1">
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                    Opening differs &gt;5% from yesterday&apos;s closing ({r.yesterday_closing}).
                  </div>
                )}
              </div>
            );
          })}

          <button
            type="submit"
            disabled={saving}
            className="w-full py-3 rounded-xl bg-emerald-600 text-white font-semibold text-sm flex items-center justify-center gap-2 hover:bg-emerald-700 disabled:opacity-60"
          >
            <Save className="w-4 h-4" />
            {saving ? "Saving..." : "Save Day"}
          </button>
        </div>
      )}
    </form>
  );
}
