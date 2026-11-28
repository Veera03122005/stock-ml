import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Camera as CapCamera, CameraResultType, CameraSource } from "@capacitor/camera";
import { Capacitor } from "@capacitor/core";
import {
  AlertTriangle,
  ArrowLeft,
  Camera,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Sparkles,
  Upload,
} from "lucide-react";
import { api, ApiError } from "../api/client";
import { ActionButton } from "../components/ActionButton";
import { Badge } from "../components/Badge";
import { EmptyState } from "../components/EmptyState";
import { SkeletonCards } from "../components/Skeleton";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type { ImportCommitResponse, ImportItemOption, ImportRowPreview } from "../types";

export function ImportPage() {
  const { selectedRid, user } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();
  const cameraInputRef = useRef<HTMLInputElement | null>(null);

  const [items, setItems] = useState<ImportItemOption[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [commitTick, setCommitTick] = useState(0);
  const [shakeTick, setShakeTick] = useState(0);
  const [importId, setImportId] = useState<number | null>(null);
  const [filename, setFilename] = useState<string>("");
  const [rows, setRows] = useState<ImportRowPreview[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [commitResult, setCommitResult] = useState<ImportCommitResponse | null>(null);

  useEffect(() => {
    if (!selectedRid || user?.role === "staff") {
      setItems([]);
      return;
    }
    api
      .listItems(selectedRid)
      .then((res) => setItems(res.items.filter((i) => i.is_active).map((i) => ({ id: i.id, name: i.name, unit: i.unit }))))
      .catch(() => setItems([]));
  }, [selectedRid, user?.role]);

  if (!selectedRid) {
    return <EmptyState icon={<FileSpreadsheet className="w-4 h-4" />} message="Select or create a restaurant first." />;
  }

  const handleDownloadTemplate = async () => {
    setError(null);
    try {
      await api.downloadImportTemplate(selectedRid);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not download template.");
    }
  };

  const uploadFile = async (targetFile: File) => {
    setUploading(true);
    setError(null);
    setCommitResult(null);
    try {
      const res = await api.uploadImportSheet(selectedRid, targetFile);
      setImportId(res.import.id);
      setFilename(res.import.filename);
      setRows(res.import.rows);
      const previewItems = res.items?.length ? res.items : res.import.items || [];
      if (previewItems.length > 0) {
        setItems(previewItems);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not parse uploaded file.");
      setShakeTick((k) => k + 1);
    } finally {
      setUploading(false);
    }
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError("Choose a file or capture a photo first.");
      setShakeTick((k) => k + 1);
      return;
    }
    await uploadFile(file);
  };

  const handleCapturePhoto = async () => {
    setError(null);
    if (Capacitor.isNativePlatform()) {
      try {
        const photo = await CapCamera.getPhoto({
          quality: 90,
          width: 1600,
          allowEditing: false,
          correctOrientation: true,
          resultType: CameraResultType.DataUrl,
          source: CameraSource.Camera,
        });
        if (!photo.dataUrl) return;
        const blobResp = await fetch(photo.dataUrl);
        const blob = await blobResp.blob();
        const ext = photo.format === "png" ? "png" : "jpg";
        const capturedFile = new File([blob], `capture_${Date.now()}.${ext}`, {
          type: blob.type || (ext === "png" ? "image/png" : "image/jpeg"),
        });
        setFile(capturedFile);
        await uploadFile(capturedFile);
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        if (!msg.toLowerCase().includes("cancel")) {
          setError(`Camera capture failed: ${msg}`);
        }
      }
      return;
    }
    cameraInputRef.current?.click();
  };

  const updateRow = (idx: number, patch: Partial<ImportRowPreview>) => {
    setRows((prev) =>
      prev.map((row) => {
        if (row.row_index !== idx) return row;
        const next = { ...row, ...patch };
        if (patch.item_id !== undefined) {
          const found = items.find((it) => it.id === patch.item_id) || null;
          next.matched_item_name = found ? found.name : null;
          next.unit = found ? found.unit : next.unit;
        }
        const opening = Number(next.opening ?? 0);
        const delivered = Number(next.delivered ?? 0);
        const closing = Number(next.closing ?? 0);
        const wasted = Number(next.wasted ?? 0);
        const consumption = Number((opening + delivered - closing - wasted).toFixed(2));
        next.consumption = Number.isFinite(consumption) ? consumption : null;
        return next;
      }),
    );
  };

  const handleCommit = async () => {
    if (!importId) return;
    setCommitting(true);
    setError(null);
    try {
      const res = await api.commitImportSheet(selectedRid, importId, rows);
      setCommitResult(res);
      setCommitTick((k) => k + 1);
      showToast(`Committed ${res.saved_count} rows as submitted`, "ok");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not commit imported rows.");
      setShakeTick((k) => k + 1);
    } finally {
      setCommitting(false);
    }
  };

  const errorCount = rows.filter((r) => !r.item_id || (r.consumption !== null && r.consumption < 0) || r.errors.length > 0).length;

  return (
    <div className="space-y-3.5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => navigate("/entry")}
            className="ss-btn ss-btn-secondary min-h-[38px] px-2.5"
            aria-label="Back to Daily Entry"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <div>
            <h1 className="ss-page-title">Import Stock Sheet</h1>
            <p className="text-xs text-muted">Upload CSV/Excel or PDF/Photo, verify matches, then commit.</p>
          </div>
        </div>
        <button
          type="button"
          onClick={handleDownloadTemplate}
          className="ss-btn ss-btn-secondary min-h-[38px] px-2.5 text-xs shrink-0"
        >
          <Download className="w-3.5 h-3.5" />
          Template
        </button>
      </div>

      <form onSubmit={handleUpload} className="ss-card space-y-2.5 ss-enter">
        <div className="text-xs font-semibold text-text flex items-center gap-1.5">
          <FileSpreadsheet className="w-4 h-4 text-brand shrink-0" />
          Capture Photo or Choose CSV / XLSX (&le; 5 MB) / PDF (&le; 10 MB)
        </div>

        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            disabled={uploading}
            onClick={() => void handleCapturePhoto()}
            className="ss-btn ss-btn-primary text-xs"
          >
            <Camera className="w-4 h-4" />
            Capture &amp; Upload
          </button>

          <label className="ss-btn ss-btn-secondary text-xs cursor-pointer bg-brand-soft border-brand/25 text-brand">
            <FileSpreadsheet className="w-4 h-4" />
            <span>Choose File</span>
            <input
              type="file"
              accept=".csv,.xlsx,.pdf,.jpg,.jpeg,.png"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="hidden"
            />
          </label>
        </div>

        <input
          ref={cameraInputRef}
          type="file"
          accept="image/*"
          capture="environment"
          onChange={(e) => {
            const chosen = e.target.files?.[0];
            if (chosen) {
              setFile(chosen);
              void uploadFile(chosen);
            }
          }}
          className="hidden"
        />

        {file && (
          <div className="text-[11px] text-muted truncate">
            Selected: <span className="font-semibold text-text">{file.name}</span>
          </div>
        )}

        <ActionButton
          type="submit"
          loading={uploading}
          disabled={!file}
          shakeTrigger={!importId ? shakeTick : 0}
          icon={<Upload className="w-4 h-4" />}
          className="w-full"
        >
          Upload &amp; Preview
        </ActionButton>
      </form>

      {error && (
        <div className="text-xs text-bad bg-bad-bg border border-bad/25 rounded-ctl p-3 flex items-start gap-2 ss-shake">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {commitResult && (
        <div className="text-xs bg-ok-bg border border-ok/25 rounded-ctl p-3 space-y-1.5 text-ok ss-slide-in">
          <div className="flex items-center gap-1.5 font-semibold">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>
              {commitResult.saved_count} rows saved as submitted, {commitResult.skipped_count} skipped.
            </span>
          </div>
          {commitResult.skipped.length > 0 && (
            <ul className="list-disc pl-5 text-[11px] text-bad space-y-0.5">
              {commitResult.skipped.map((s, idx) => (
                <li key={idx}>
                  Row {s.row_index + 1}: {s.error}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {uploading ? (
        <SkeletonCards count={3} lines={2} />
      ) : (
        rows.length > 0 && (
          <div className="space-y-2.5">
            <div className="flex items-center justify-between text-xs px-1">
              <span className="font-semibold text-text truncate">
                Preview: {filename} ({rows.length} rows)
              </span>
              {errorCount > 0 ? (
                <Badge tone="bad">{errorCount} need review</Badge>
              ) : (
                <Badge tone="ok">Ready</Badge>
              )}
            </div>

            <div className="space-y-2.5">
              {rows.map((r, idx) => {
                const negConsumption = r.consumption !== null && r.consumption < 0;
                const hasErr = r.errors.length > 0 || !r.item_id || negConsumption;
                return (
                  <div
                    key={r.row_index}
                    style={{ animationDelay: `${Math.min(idx, 7) * 70}ms` }}
                    className={`ss-card ss-enter space-y-2 ${hasErr ? "border-bad/50" : ""}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-text flex items-center gap-1.5 flex-wrap">
                          <span>Row #{r.row_index + 1}</span>
                          {r.raw_item && (
                            <span className="text-[11px] font-normal text-muted">
                              (from &ldquo;{r.raw_item}&rdquo;{r.match_score ? ` · ${r.match_score}%` : ""})
                            </span>
                          )}
                        </div>
                        {r.ai_extracted && (
                          <Badge tone="info" className="mt-1">
                            <Sparkles className="w-3 h-3" /> Read by AI
                          </Badge>
                        )}
                      </div>
                      <input
                        type="date"
                        value={r.date}
                        onChange={(e) => updateRow(r.row_index, { date: e.target.value })}
                        className="ss-input min-h-[36px] px-2 py-1 text-xs"
                      />
                    </div>

                    <label className="block">
                      <span className="ss-label">Matched Item</span>
                      <select
                        value={r.item_id ?? ""}
                        onChange={(e) =>
                          updateRow(r.row_index, { item_id: e.target.value ? Number(e.target.value) : null })
                        }
                        className={`ss-input mt-0.5 w-full text-xs ${!r.item_id ? "border-bad text-bad" : ""}`}
                      >
                        <option value="">-- Select matching item --</option>
                        {items.map((it) => (
                          <option key={it.id} value={it.id}>
                            {it.name} ({it.unit})
                          </option>
                        ))}
                      </select>
                    </label>

                    <div className="grid grid-cols-4 gap-1.5">
                      {(
                        [
                          ["opening", "Open"],
                          ["delivered", "Deliv"],
                          ["closing", "Close"],
                          ["wasted", "Waste"],
                        ] as const
                      ).map(([field, label]) => (
                        <label key={field} className="block">
                          <span className="ss-label text-[11px]">{label}</span>
                          <input
                            type="number"
                            inputMode="decimal"
                            step="0.1"
                            min="0"
                            value={r[field] ?? ""}
                            onChange={(e) =>
                              updateRow(r.row_index, {
                                [field]: e.target.value === "" ? null : Number(e.target.value),
                              })
                            }
                            className="ss-input mt-0.5 w-full px-2 py-1 text-xs"
                          />
                        </label>
                      ))}
                    </div>

                    <div className="flex items-center justify-between text-[11px] pt-1.5 border-t border-line">
                      <span className="text-muted">Computed consumption</span>
                      <span className={`font-semibold tabular-nums ${negConsumption ? "text-bad" : "text-text"}`}>
                        {r.consumption ?? "—"} {r.unit || ""}
                      </span>
                    </div>

                    {r.errors.map((errMsg, errIdx) => (
                      <div key={errIdx} className="text-[11px] text-bad flex items-center gap-1">
                        <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                        <span>{errMsg}</span>
                      </div>
                    ))}
                    {r.warnings.map((warnMsg, wIdx) => (
                      <div key={wIdx} className="text-[11px] text-warn flex items-center gap-1">
                        <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                        <span>{warnMsg}</span>
                      </div>
                    ))}
                  </div>
                );
              })}
            </div>

            <ActionButton
              type="button"
              loading={committing}
              disabled={Boolean(commitResult)}
              onClick={handleCommit}
              successTrigger={commitTick}
              successLabel="Saved"
              shakeTrigger={shakeTick}
              icon={<CheckCircle2 className="w-4 h-4" />}
              className="w-full text-sm"
            >
              {commitResult ? "Committed" : "Commit Import as Submitted"}
            </ActionButton>
          </div>
        )
      )}
    </div>
  );
}
