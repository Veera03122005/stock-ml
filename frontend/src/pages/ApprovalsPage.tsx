import React, { useEffect, useRef, useState } from "react";
import { Check, CheckCheck, CheckCircle2, Edit3 } from "lucide-react";
import { api, ApiError } from "../api/client";
import { ActionButton } from "../components/ActionButton";
import { Badge } from "../components/Badge";
import { EmptyState } from "../components/EmptyState";
import { SkeletonCards } from "../components/Skeleton";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { useFirstEnter } from "../lib/motion";
import type { DailyEntry } from "../types";

export function ApprovalsPage() {
  const { selectedRid } = useAuth();
  const { showToast } = useToast();
  const corrFormRef = useRef<HTMLFormElement | null>(null);
  const [entries, setEntries] = useState<DailyEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [approvingAll, setApprovingAll] = useState(false);
  const [approvingId, setApprovingId] = useState<number | null>(null);
  const [approveAllTick, setApproveAllTick] = useState(0);
  const [approvedTickMap, setApprovedTickMap] = useState<Record<number, number>>({});
  const [correcting, setCorrecting] = useState<DailyEntry | null>(null);
  const [closing, setClosing] = useState("");
  const [wasted, setWasted] = useState("");
  const [reason, setReason] = useState("");
  const [corrReasonErr, setCorrReasonErr] = useState<string | null>(null);
  const [savingCorr, setSavingCorr] = useState(false);
  const [corrTick, setCorrTick] = useState(0);
  const [corrShake, setCorrShake] = useState(0);
  const [err, setErr] = useState<string | null>(null);

  const enter = useFirstEnter(!loading);

  useEffect(() => {
    if (correcting) {
      corrFormRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }, [correcting?.id]);

  const load = async () => {
    if (!selectedRid) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const res = await api.listEntries(selectedRid);
      setEntries(res.entries);
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to load entries.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [selectedRid]);

  const submitted = entries.filter((e) => e.status === "submitted");
  const approved = entries.filter((e) => e.status === "approved").slice(0, 20);

  const approveIds = async (ids: number[], isAll = false) => {
    if (!selectedRid || ids.length === 0) return;
    setErr(null);
    if (isAll) setApprovingAll(true);
    else setApprovingId(ids[0]);
    try {
      const res = await api.approveEntries(selectedRid, { entry_ids: ids });
      const text = `Approved ${res.approved_count} entries.`;
      showToast(text, "ok");
      if (isAll) setApproveAllTick((k) => k + 1);
      else setApprovedTickMap((m) => ({ ...m, [ids[0]]: (m[ids[0]] || 0) + 1 }));
      window.dispatchEvent(new Event("smartstock:alerts-updated"));
      await load();
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Approval failed.");
    } finally {
      setApprovingAll(false);
      setApprovingId(null);
    }
  };

  const handleCorrect = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!correcting) return;
    setErr(null);
    setCorrReasonErr(null);
    if (!reason.trim()) {
      setCorrReasonErr("Enter a reason for the correction.");
      setCorrShake((k) => k + 1);
      return;
    }
    setSavingCorr(true);
    try {
      await api.updateEntry(correcting.id, {
        closing: parseFloat(closing),
        wasted: parseFloat(wasted),
        reason: reason.trim(),
      });
      const okMsg = `Corrected ${correcting.item_name} (${correcting.entry_date}) with audit log.`;
      setCorrTick((k) => k + 1);
      showToast(okMsg, "ok");
      setCorrecting(null);
      setReason("");
      setCorrReasonErr(null);
      await load();
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Correction failed.");
      setCorrShake((k) => k + 1);
    } finally {
      setSavingCorr(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h1 className="ss-page-title">Approvals</h1>
          <p className="text-xs text-muted">Approve submitted counts or issue audited corrections.</p>
        </div>
        {!loading && submitted.length > 0 && (
          <ActionButton
            type="button"
            loading={approvingAll}
            successTrigger={approveAllTick}
            successLabel="Approved"
            icon={<CheckCheck className="w-3.5 h-3.5" />}
            onClick={() => void approveIds(submitted.map((s) => s.id), true)}
            className="shrink-0 text-xs"
          >
            Approve All ({submitted.length})
          </ActionButton>
        )}
      </div>

      {err && (
        <div className="text-xs text-bad bg-bad-bg border border-bad/25 rounded-ctl p-2.5 ss-shake">
          {err}
        </div>
      )}

      {loading ? (
        <SkeletonCards count={4} lines={2} />
      ) : (
        <>
          <section className="space-y-2">
            <h2 className="ss-label uppercase tracking-wide">
              Pending Approval ({submitted.length})
            </h2>
            {submitted.length === 0 ? (
              <EmptyState icon={<CheckCircle2 className="w-4 h-4" />} message="No pending approvals" tone="ok" />
            ) : (
              submitted.map((e, idx) => (
                <div
                  key={e.id}
                  style={enter.cardStyle(idx)}
                  className={`ss-card flex items-center justify-between gap-2 ${enter.cardClass}`}
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="ss-card-title truncate">{e.item_name || `Item #${e.item_id}`}</span>
                      <Badge tone="warn">submitted</Badge>
                      {(e.opening_source === "scale" || e.closing_source === "scale") && (
                        <Badge tone="info">Scale</Badge>
                      )}
                    </div>
                    <div className="text-xs text-muted">
                      {e.entry_date} · Used {e.consumption} {e.unit} · Waste {e.wasted} · Close {e.closing}
                    </div>
                  </div>
                  <ActionButton
                    type="button"
                    variant="secondary"
                    loading={approvingId === e.id}
                    successTrigger={approvedTickMap[e.id] || 0}
                    successLabel="Approved"
                    icon={<Check className="w-3.5 h-3.5 text-brand" />}
                    onClick={() => void approveIds([e.id])}
                    className="shrink-0 bg-brand-soft border-brand/25 text-brand text-xs"
                  >
                    Approve
                  </ActionButton>
                </div>
              ))
            )}
          </section>

          <section className="space-y-2">
            <h2 className="ss-label uppercase tracking-wide">
              Recent Approved ({approved.length})
            </h2>
            {approved.map((e, idx) => (
              <div key={e.id} className="space-y-2">
                <div
                  style={enter.cardStyle(idx)}
                  className={`ss-card flex items-center justify-between gap-2 ${enter.cardClass}`}
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="ss-card-title truncate">{e.item_name || `Item #${e.item_id}`}</span>
                      <Badge tone="ok">approved</Badge>
                      {(e.opening_source === "scale" || e.closing_source === "scale") && (
                        <Badge tone="info">Scale</Badge>
                      )}
                    </div>
                    <div className="text-xs text-muted">
                      {e.entry_date} · Used {e.consumption} {e.unit} · Waste {e.wasted} · Close {e.closing}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setCorrecting(e);
                      setClosing(String(e.closing));
                      setWasted(String(e.wasted));
                      setReason("");
                      setCorrReasonErr(null);
                      setErr(null);
                    }}
                    className="ss-btn ss-btn-secondary min-h-[36px] px-2.5 text-xs shrink-0"
                  >
                    <Edit3 className="w-3.5 h-3.5" /> Correct
                  </button>
                </div>

                {correcting?.id === e.id && (
                  <form
                    ref={corrFormRef}
                    noValidate
                    onSubmit={handleCorrect}
                    className="ss-card border-warn/40 bg-warn-bg/40 space-y-2.5 ss-slide-in"
                  >
                    <div className="ss-card-title text-warn">
                      Correct Approved Entry: {correcting.item_name} ({correcting.entry_date})
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <label className="block">
                        <span className="ss-label">Closing</span>
                        <input
                          type="number"
                          inputMode="decimal"
                          step="0.1"
                          value={closing}
                          onChange={(ev) => setClosing(ev.target.value)}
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
                          onChange={(ev) => setWasted(ev.target.value)}
                          className="ss-input mt-0.5 w-full"
                        />
                      </label>
                    </div>
                    <label className="block">
                      <span className="ss-label">Mandatory Correction Reason</span>
                      <input
                        type="text"
                        value={reason}
                        onChange={(ev) => {
                          setReason(ev.target.value);
                          if (corrReasonErr) setCorrReasonErr(null);
                        }}
                        placeholder="e.g., Recounted cold storage crate"
                        className={`ss-input mt-0.5 w-full text-xs ${
                          corrReasonErr ? "border-bad ss-shake" : ""
                        }`}
                      />
                      {corrReasonErr && (
                        <div className="mt-1 text-[11px] text-bad font-medium">{corrReasonErr}</div>
                      )}
                    </label>
                    <div className="flex gap-2">
                      <ActionButton
                        type="submit"
                        loading={savingCorr}
                        successTrigger={corrTick}
                        successLabel="Saved"
                        shakeTrigger={corrShake}
                        className="flex-1"
                      >
                        Save Correction
                      </ActionButton>
                      <button
                        type="button"
                        onClick={() => {
                          setCorrecting(null);
                          setCorrReasonErr(null);
                        }}
                        className="ss-btn ss-btn-secondary text-xs"
                      >
                        Cancel
                      </button>
                    </div>
                  </form>
                )}
              </div>
            ))}
          </section>
        </>
      )}
    </div>
  );
}
