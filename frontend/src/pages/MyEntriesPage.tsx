import React, { useEffect, useState } from "react";
import { History, Lock, Pencil } from "lucide-react";
import { api, ApiError } from "../api/client";
import { ActionButton } from "../components/ActionButton";
import { Badge } from "../components/Badge";
import { EmptyState } from "../components/EmptyState";
import { SkeletonCards } from "../components/Skeleton";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { useFirstEnter } from "../lib/motion";
import type { DailyEntry } from "../types";

export function MyEntriesPage() {
  const { selectedRid } = useAuth();
  const { showToast } = useToast();
  const [entries, setEntries] = useState<DailyEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState<DailyEntry | null>(null);
  const [closing, setClosing] = useState("");
  const [wasted, setWasted] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveTick, setSaveTick] = useState(0);
  const [shakeTick, setShakeTick] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const enter = useFirstEnter(!loading && entries.length > 0);

  const today = new Date().toISOString().slice(0, 10);

  const load = async () => {
    if (!selectedRid) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const res = await api.listEntries(selectedRid);
      setEntries(res.entries);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load your entries.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [selectedRid]);

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    setError(null);
    setSaving(true);
    try {
      await api.updateEntry(editing.id, {
        closing: parseFloat(closing),
        wasted: parseFloat(wasted),
      });
      setSaveTick((k) => k + 1);
      showToast(`Updated ${editing.item_name || "entry"}`, "ok");
      setEditing(null);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to update entry.");
      setShakeTick((k) => k + 1);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-3.5">
      <div>
        <h1 className="ss-page-title">My Entries</h1>
        <p className="text-xs text-muted">Same-day submitted entries can be edited until approved.</p>
      </div>

      {error && <div className="text-xs text-bad bg-bad-bg border border-bad/25 rounded-ctl p-3 ss-shake">{error}</div>}

      {editing && (
        <form onSubmit={handleSaveEdit} className="ss-card border-brand/40 bg-brand-soft/35 space-y-2.5 ss-slide-in">
          <div className="ss-card-title">
            Edit {editing.item_name} ({editing.entry_date})
          </div>
          <div className="grid grid-cols-2 gap-2">
            <label className="block">
              <span className="ss-label">Closing</span>
              <input
                type="number"
                inputMode="decimal"
                step="0.1"
                value={closing}
                onChange={(e) => setClosing(e.target.value)}
                className="ss-input mt-0.5 w-full"
              />
            </label>
            <label className="block">
              <span className="ss-label">Wasted</span>
              <input
                type="number"
                inputMode="decimal"
                step="0.1"
                value={wasted}
                onChange={(e) => setWasted(e.target.value)}
                className="ss-input mt-0.5 w-full"
              />
            </label>
          </div>
          <div className="flex gap-2">
            <ActionButton
              type="submit"
              loading={saving}
              successTrigger={saveTick}
              successLabel="Saved"
              shakeTrigger={shakeTick}
              className="flex-1"
            >
              Save Changes
            </ActionButton>
            <button type="button" onClick={() => setEditing(null)} className="ss-btn ss-btn-secondary text-xs">
              Cancel
            </button>
          </div>
        </form>
      )}

      {loading ? (
        <SkeletonCards count={4} lines={2} />
      ) : entries.length === 0 ? (
        <EmptyState icon={<History className="w-4 h-4" />} message="You haven't submitted any entries yet." />
      ) : (
        <div className="space-y-2.5">
          {entries.map((e, idx) => {
            const canEdit = e.status === "submitted" && e.entry_date === today;
            return (
              <div
                key={e.id}
                style={enter.cardStyle(idx)}
                className={`ss-card space-y-1.5 ${enter.cardClass}`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="ss-card-title truncate flex items-center gap-1.5 flex-wrap">
                    <span>{e.item_name || `Item #${e.item_id}`}</span>
                    <span className="ss-unit">{e.entry_date}</span>
                    {(e.opening_source === "scale" || e.closing_source === "scale") && (
                      <Badge tone="info">Scale</Badge>
                    )}
                  </div>
                  <Badge tone={e.status === "approved" ? "ok" : "warn"}>{e.status}</Badge>
                </div>
                <div className="text-xs text-muted flex flex-wrap gap-x-3 gap-y-0.5">
                  <span>Open: {e.opening}</span>
                  <span>Del: {e.delivered}</span>
                  <span>Close: {e.closing}</span>
                  <span>Waste: {e.wasted}</span>
                  <span className="font-semibold text-text">Used: {e.consumption}</span>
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
                      className="inline-flex items-center gap-1 text-xs font-semibold text-brand"
                    >
                      <Pencil className="w-3.5 h-3.5" /> Edit
                    </button>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-[11px] text-muted">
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
