import React, { useEffect, useState } from "react";
import { Check, CheckCheck, Edit3 } from "lucide-react";
import { api, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { DailyEntry } from "../types";

export function ApprovalsPage() {
  const { selectedRid } = useAuth();
  const [entries, setEntries] = useState<DailyEntry[]>([]);
  const [correcting, setCorrecting] = useState<DailyEntry | null>(null);
  const [closing, setClosing] = useState("");
  const [wasted, setWasted] = useState("");
  const [reason, setReason] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    if (!selectedRid) return;
    try {
      const res = await api.listEntries(selectedRid);
      setEntries(res.entries);
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to load entries.");
    }
  };

  useEffect(() => {
    void load();
  }, [selectedRid]);

  const submitted = entries.filter((e) => e.status === "submitted");
  const approved = entries.filter((e) => e.status === "approved").slice(0, 20);

  const approveIds = async (ids: number[]) => {
    if (!selectedRid || ids.length === 0) return;
    setErr(null);
    setMsg(null);
    try {
      const res = await api.approveEntries(selectedRid, { entry_ids: ids });
      setMsg(`Approved ${res.approved_count} entries.`);
      await load();
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Approval failed.");
    }
  };

  const handleCorrect = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!correcting) return;
    setErr(null);
    setMsg(null);
    try {
      await api.updateEntry(correcting.id, {
        closing: parseFloat(closing),
        wasted: parseFloat(wasted),
        reason: reason.trim(),
      });
      setMsg(`Corrected ${correcting.item_name} (${correcting.entry_date}) with audit log.`);
      setCorrecting(null);
      setReason("");
      await load();
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Correction failed.");
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-bold text-slate-900">Approvals</h1>
          <p className="text-xs text-slate-500">Approve submitted counts or issue audited corrections.</p>
        </div>
        {submitted.length > 0 && (
          <button
            type="button"
            onClick={() => void approveIds(submitted.map((s) => s.id))}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-emerald-600 text-white text-xs font-semibold"
          >
            <CheckCheck className="w-3.5 h-3.5" />
            Approve All ({submitted.length})
          </button>
        )}
      </div>

      {msg && <div className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-xl p-2.5">{msg}</div>}
      {err && <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-2.5">{err}</div>}

      {correcting && (
        <form onSubmit={handleCorrect} className="bg-amber-50 border border-amber-200 rounded-2xl p-3.5 space-y-2.5">
          <div className="text-xs font-bold text-amber-900">
            Correct Approved Entry: {correcting.item_name} ({correcting.entry_date})
          </div>
          <div className="grid grid-cols-2 gap-2">
            <label className="text-[11px] font-medium text-slate-700">
              Closing
              <input
                type="number"
                step="0.1"
                required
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
                required
                value={wasted}
                onChange={(e) => setWasted(e.target.value)}
                className="mt-0.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
              />
            </label>
          </div>
          <label className="block text-[11px] font-medium text-slate-700">
            Mandatory Correction Reason
            <input
              type="text"
              required
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g., Recounted cold storage crate"
              className="mt-0.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
            />
          </label>
          <div className="flex gap-2">
            <button type="submit" className="flex-1 py-2 rounded-xl bg-amber-600 text-white text-xs font-semibold">
              Save Correction
            </button>
            <button type="button" onClick={() => setCorrecting(null)} className="px-3 py-2 rounded-xl border border-slate-300 bg-white text-xs">
              Cancel
            </button>
          </div>
        </form>
      )}

      <section className="space-y-2">
        <h2 className="text-xs font-bold uppercase tracking-wide text-slate-500">
          Pending Approval ({submitted.length})
        </h2>
        {submitted.length === 0 ? (
          <div className="bg-white border border-slate-200 rounded-2xl p-3.5 text-xs text-slate-500">
            No pending entries to approve.
          </div>
        ) : (
          submitted.map((e) => (
            <div key={e.id} className="bg-white border border-slate-200 rounded-2xl p-3 flex items-center justify-between gap-2">
              <div className="min-w-0">
                <div className="font-semibold text-sm text-slate-900 truncate">
                  {e.item_name || `Item #${e.item_id}`} <span className="text-xs font-normal text-slate-500">· {e.entry_date}</span>
                </div>
                <div className="text-xs text-slate-600">
                  Used {e.consumption} {e.unit} · Waste {e.wasted} · Close {e.closing}
                </div>
              </div>
              <button
                type="button"
                onClick={() => void approveIds([e.id])}
                className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-semibold"
              >
                <Check className="w-3.5 h-3.5" /> Approve
              </button>
            </div>
          ))
        )}
      </section>

      <section className="space-y-2">
        <h2 className="text-xs font-bold uppercase tracking-wide text-slate-500">
          Recent Approved ({approved.length})
        </h2>
        {approved.map((e) => (
          <div key={e.id} className="bg-white border border-slate-200 rounded-2xl p-3 flex items-center justify-between gap-2">
            <div className="min-w-0">
              <div className="font-semibold text-sm text-slate-900 truncate">
                {e.item_name || `Item #${e.item_id}`} <span className="text-xs font-normal text-slate-500">· {e.entry_date}</span>
              </div>
              <div className="text-xs text-slate-600">
                Used {e.consumption} {e.unit} · Waste {e.wasted} · Close {e.closing}
              </div>
            </div>
            <button
              type="button"
              onClick={() => {
                setCorrecting(e);
                setClosing(String(e.closing));
                setWasted(String(e.wasted));
              }}
              className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl border border-slate-300 text-slate-700 text-xs font-medium"
            >
              <Edit3 className="w-3.5 h-3.5" /> Correct
            </button>
          </div>
        ))}
      </section>
    </div>
  );
}
