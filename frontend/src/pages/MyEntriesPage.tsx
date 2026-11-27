import React, { useEffect, useState } from "react";
import { Lock, Pencil } from "lucide-react";
import { api, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { DailyEntry } from "../types";

export function MyEntriesPage() {
  const { selectedRid } = useAuth();
  const [entries, setEntries] = useState<DailyEntry[]>([]);
  const [editing, setEditing] = useState<DailyEntry | null>(null);
  const [closing, setClosing] = useState("");
  const [wasted, setWasted] = useState("");
  const [error, setError] = useState<string | null>(null);

  const today = new Date().toISOString().slice(0, 10);

  const load = async () => {
    if (!selectedRid) return;
    try {
      const res = await api.listEntries(selectedRid);
      setEntries(res.entries);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load your entries.");
    }
  };

  useEffect(() => {
    void load();
  }, [selectedRid]);

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    setError(null);
    try {
      await api.updateEntry(editing.id, {
        closing: parseFloat(closing),
        wasted: parseFloat(wasted),
      });
      setEditing(null);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to update entry.");
    }
  };

  return (
    <div className="space-y-3">
      <div>
        <h1 className="text-lg font-bold text-slate-900">My Entries</h1>
        <p className="text-xs text-slate-500">Same-day submitted entries can be edited until approved.</p>
      </div>

      {error && <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-3">{error}</div>}

      {editing && (
        <form onSubmit={handleSaveEdit} className="bg-emerald-50 border border-emerald-200 rounded-2xl p-3.5 space-y-2.5">
          <div className="text-xs font-bold text-emerald-900">
            Edit {editing.item_name} ({editing.entry_date})
          </div>
          <div className="grid grid-cols-2 gap-2">
            <label className="text-[11px] font-medium text-slate-700">
              Closing
              <input
                type="number"
                step="0.1"
                value={closing}
                onChange={(e) => setClosing(e.target.value)}
                className="mt-0.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
              />
            </label>
            <label className="text-[11px] font-medium text-slate-700">
              Wasted
              <input
                type="number"
                step="0.1"
                value={wasted}
                onChange={(e) => setWasted(e.target.value)}
                className="mt-0.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
              />
            </label>
          </div>
          <div className="flex gap-2">
            <button type="submit" className="flex-1 py-2 rounded-xl bg-emerald-600 text-white text-xs font-semibold">
              Save Changes
            </button>
            <button type="button" onClick={() => setEditing(null)} className="px-3 py-2 rounded-xl border border-slate-300 bg-white text-xs">
              Cancel
            </button>
          </div>
        </form>
      )}

      {entries.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-2xl p-4 text-xs text-slate-500">
          You haven&apos;t submitted any entries yet.
        </div>
      ) : (
        <div className="space-y-2">
          {entries.map((e) => {
            const canEdit = e.status === "submitted" && e.entry_date === today;
            return (
              <div key={e.id} className="bg-white border border-slate-200 rounded-2xl p-3 space-y-1.5">
                <div className="flex items-center justify-between">
                  <div className="font-semibold text-sm text-slate-900">
                    {e.item_name || `Item #${e.item_id}`}
                    <span className="ml-2 text-xs font-normal text-slate-500">{e.entry_date}</span>
                  </div>
                  <span
                    className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${
                      e.status === "approved" ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    {e.status}
                  </span>
                </div>
                <div className="text-xs text-slate-600 flex flex-wrap gap-x-3 gap-y-0.5">
                  <span>Open: {e.opening}</span>
                  <span>Del: {e.delivered}</span>
                  <span>Close: {e.closing}</span>
                  <span>Waste: {e.wasted}</span>
                  <span className="font-semibold text-slate-900">Used: {e.consumption}</span>
                </div>
                <div className="pt-1 flex justify-end">
                  {canEdit ? (
                    <button
                      type="button"
                      onClick={() => {
                        setEditing(e);
                        setClosing(String(e.closing));
                        setWasted(String(e.wasted));
                      }}
                      className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700"
                    >
                      <Pencil className="w-3.5 h-3.5" /> Edit
                    </button>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-[11px] text-slate-400">
                      <Lock className="w-3 h-3" /> {e.status === "approved" ? "Approved (locked)" : "Past day (locked)"}
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
