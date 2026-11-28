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
import { useAuth } from "../context/AuthContext";
import type { ImportCommitResponse, ImportItemOption, ImportRowPreview } from "../types";

export function ImportPage() {
  const { selectedRid, user } = useAuth();
  const navigate = useNavigate();
  const cameraInputRef = useRef<HTMLInputElement | null>(null);

  const [items, setItems] = useState<ImportItemOption[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [committing, setCommitting] = useState(false);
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
    return <div className="text-sm text-slate-600 p-3">Select or create a restaurant first.</div>;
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
      if (res.items && res.items.length > 0) {
        setItems(res.items);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not parse uploaded file.");
    } finally {
      setUploading(false);
    }
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError("Choose a file or capture a photo first.");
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
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not commit imported rows.");
    } finally {
      setCommitting(false);
    }
  };

  const errorCount = rows.filter((r) => !r.item_id || (r.consumption !== null && r.consumption < 0) || r.errors.length > 0).length;

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => navigate("/entry")}
            className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-100"
            aria-label="Back to Daily Entry"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <div>
            <h1 className="text-lg font-bold text-slate-900">Import Stock Sheet or Photo</h1>
            <p className="text-xs text-slate-500">Upload CSV/Excel or PDF/Photo, verify matches, then commit.</p>
          </div>
        </div>
        <button
          type="button"
          onClick={handleDownloadTemplate}
          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl border border-slate-300 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-50 shrink-0"
        >
          <Download className="w-3.5 h-3.5" />
          Template
        </button>
      </div>

      <form onSubmit={handleUpload} className="rounded-2xl border border-slate-200 bg-white p-3.5 space-y-2.5">
        <div className="text-xs font-semibold text-slate-700 flex items-center gap-1.5">
          <FileSpreadsheet className="w-4 h-4 text-emerald-600" />
          Capture Photo or Choose CSV / XLSX (&le; 5 MB) / PDF (&le; 10 MB)
        </div>

        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            disabled={uploading}
            onClick={() => void handleCapturePhoto()}
            className="py-2 px-3 rounded-xl bg-emerald-600 text-white text-xs font-semibold flex items-center justify-center gap-1.5 hover:bg-emerald-700 disabled:opacity-50"
          >
            <Camera className="w-4 h-4" />
            Capture &amp; Upload
          </button>

          <label className="py-2 px-3 rounded-xl border border-emerald-300 bg-emerald-50 text-emerald-800 text-xs font-semibold flex items-center justify-center gap-1.5 hover:bg-emerald-100 cursor-pointer">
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
          <div className="text-[11px] text-slate-600 truncate">
            Selected: <span className="font-semibold text-slate-800">{file.name}</span>
          </div>
        )}

        <button
          type="submit"
          disabled={uploading || !file}
          className="w-full py-2.5 rounded-xl bg-slate-900 text-white text-xs font-semibold flex items-center justify-center gap-2 hover:bg-slate-800 disabled:opacity-50"
        >
          <Upload className="w-4 h-4" />
          {uploading ? "Parsing file..." : "Upload & Preview"}
        </button>
      </form>

      {error && (
        <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-3 flex items-start gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {commitResult && (
        <div className="text-xs bg-emerald-50 border border-emerald-200 rounded-xl p-3 space-y-1.5 text-emerald-900">
          <div className="flex items-center gap-1.5 font-semibold">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            <span>
              {commitResult.saved_count} rows saved as submitted, {commitResult.skipped_count} skipped.
            </span>
          </div>
          {commitResult.skipped.length > 0 && (
            <ul className="list-disc pl-5 text-[11px] text-rose-800 space-y-0.5">
              {commitResult.skipped.map((s, idx) => (
                <li key={idx}>
                  Row {s.row_index + 1}: {s.error}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {rows.length > 0 && (
        <div className="space-y-2.5">
          <div className="flex items-center justify-between text-xs px-1">
            <span className="font-semibold text-slate-800 truncate">
              Preview: {filename} ({rows.length} rows)
            </span>
            {errorCount > 0 ? (
              <span className="text-rose-700 font-semibold">{errorCount} rows need review</span>
            ) : (
              <span className="text-emerald-700 font-semibold">Ready to submit</span>
            )}
          </div>

          <div className="space-y-2">
            {rows.map((r) => {
              const negConsumption = r.consumption !== null && r.consumption < 0;
              const hasErr = r.errors.length > 0 || !r.item_id || negConsumption;
              return (
                <div
                  key={r.row_index}
                  className={`rounded-2xl border p-3 space-y-2 ${
                    hasErr ? "border-rose-300 bg-rose-50/40" : "border-slate-200 bg-white"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-slate-800 flex items-center gap-1.5 flex-wrap">
                        <span>Row #{r.row_index + 1}</span>
                        {r.raw_item && (
                          <span className="text-[11px] font-normal text-slate-500">
                            (from &ldquo;{r.raw_item}&rdquo;{r.match_score ? ` · ${r.match_score}%` : ""})
                          </span>
                        )}
                      </div>
                      {r.ai_extracted && (
                        <span className="inline-flex items-center gap-1 mt-0.5 text-[10px] font-semibold px-1.5 py-0.5 rounded bg-purple-100 text-purple-800">
                          <Sparkles className="w-3 h-3" /> Read by AI, please check
                        </span>
                      )}
                    </div>
                    <input
                      type="date"
                      value={r.date}
                      onChange={(e) => updateRow(r.row_index, { date: e.target.value })}
                      className="rounded-lg border border-slate-300 px-2 py-1 text-xs bg-white"
                    />
                  </div>

                  <label className="block">
                    <span className="text-[11px] font-medium text-slate-600">Matched Item</span>
                    <select
                      value={r.item_id ?? ""}
                      onChange={(e) =>
                        updateRow(r.row_index, { item_id: e.target.value ? Number(e.target.value) : null })
                      }
                      className={`mt-0.5 w-full rounded-lg border px-2 py-1.5 text-xs bg-white ${
                        !r.item_id ? "border-rose-400 text-rose-800" : "border-slate-300 text-slate-900"
                      }`}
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
                        <span className="text-[10px] font-medium text-slate-600">{label}</span>
                        <input
                          type="number"
                          step="0.1"
                          min="0"
                          value={r[field] ?? ""}
                          onChange={(e) =>
                            updateRow(r.row_index, {
                              [field]: e.target.value === "" ? null : Number(e.target.value),
                            })
                          }
                          className="mt-0.5 w-full rounded-lg border border-slate-300 px-1.5 py-1 text-xs bg-white"
                        />
                      </label>
                    ))}
                  </div>

                  <div className="flex items-center justify-between text-[11px] pt-1 border-t border-slate-100">
                    <span className="text-slate-500">Computed consumption</span>
                    <span className={`font-bold ${negConsumption ? "text-rose-700" : "text-slate-900"}`}>
                      {r.consumption ?? "—"} {r.unit || ""}
                    </span>
                  </div>

                  {r.errors.map((errMsg, idx) => (
                    <div key={idx} className="text-[11px] text-rose-700 flex items-center gap-1">
                      <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                      <span>{errMsg}</span>
                    </div>
                  ))}
                  {r.warnings.map((warnMsg, idx) => (
                    <div key={idx} className="text-[11px] text-amber-700 flex items-center gap-1">
                      <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                      <span>{warnMsg}</span>
                    </div>
                  ))}
                </div>
              );
            })}
          </div>

          <button
            type="button"
            disabled={committing || !!commitResult}
            onClick={handleCommit}
            className="w-full py-3 rounded-xl bg-emerald-600 text-white text-sm font-semibold flex items-center justify-center gap-2 hover:bg-emerald-700 disabled:opacity-60"
          >
            <CheckCircle2 className="w-4 h-4" />
            {committing ? "Saving..." : commitResult ? "Committed" : "Commit Import as Submitted"}
          </button>
        </div>
      )}
    </div>
  );
}
