import React, { useState } from "react";
import { Laptop, Moon, Sun } from "lucide-react";
import { api, ApiError } from "../api/client";
import { ActionButton } from "../components/ActionButton";
import { Badge } from "../components/Badge";
import { useAuth } from "../context/AuthContext";
import { useTheme, type ThemeMode } from "../context/ThemeContext";
import { useToast } from "../context/ToastContext";
import { useFirstEnter } from "../lib/motion";

export function ProfilePage() {
  const { user, refreshSession, apiBaseUrl, updateApiBaseUrl } = useAuth();
  const { mode, setThemeMode } = useTheme();
  const { showToast } = useToast();
  const [name, setName] = useState(user?.name || "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [baseUrl, setBaseUrl] = useState(apiBaseUrl);
  const [saving, setSaving] = useState(false);
  const [saveTick, setSaveTick] = useState(0);
  const [urlTick, setUrlTick] = useState(0);
  const [shakeTick, setShakeTick] = useState(0);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const enter = useFirstEnter(true);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    setSaving(true);
    try {
      const payload: { name?: string; current_password?: string; new_password?: string } = {
        name: name.trim(),
      };
      if (newPassword) {
        payload.current_password = currentPassword;
        payload.new_password = newPassword;
      }
      await api.updateMe(payload);
      await refreshSession();
      setCurrentPassword("");
      setNewPassword("");
      setMsg("Profile updated.");
      setSaveTick((k) => k + 1);
      showToast("Profile updated", "ok");
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to update profile.");
      setShakeTick((k) => k + 1);
    } finally {
      setSaving(false);
    }
  };

  const handleUpdateUrl = async () => {
    await updateApiBaseUrl(baseUrl);
    setUrlTick((k) => k + 1);
    showToast("Server URL updated", "ok");
  };

  const themeOptions: Array<{ id: ThemeMode; label: string; icon: React.ReactNode }> = [
    { id: "light", label: "Light", icon: <Sun className="w-3.5 h-3.5" /> },
    { id: "dark", label: "Dark", icon: <Moon className="w-3.5 h-3.5" /> },
    { id: "system", label: "System", icon: <Laptop className="w-3.5 h-3.5" /> },
  ];

  return (
    <div className="space-y-4">
      <div>
        <h1 className="ss-page-title">Profile &amp; Appearance</h1>
        <div className="flex items-center gap-2 mt-1">
          <span className="text-xs text-muted truncate">{user?.email}</span>
          {user && <Badge tone={user.role === "owner" ? "brand" : user.role === "manager" ? "warn" : "info"}>{user.role}</Badge>}
        </div>
      </div>

      {/* 3-way theme choice */}
      <div className={`ss-card space-y-2.5 ${enter.cardClass}`} style={enter.cardStyle(0)}>
        <div className="ss-card-title">Theme</div>
        <p className="text-xs text-muted">Choose Light, Dark, or match your device appearance.</p>
        <div className="grid grid-cols-3 gap-2" role="radiogroup" aria-label="Color theme">
          {themeOptions.map((opt) => {
            const active = mode === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                role="radio"
                aria-checked={active}
                onClick={() => setThemeMode(opt.id)}
                className={`min-h-[42px] rounded-ctl border text-xs font-semibold flex items-center justify-center gap-1.5 ${
                  active
                    ? "bg-brand-soft border-brand text-brand"
                    : "bg-card border-line text-text hover:bg-bg"
                }`}
              >
                {opt.icon}
                <span>{opt.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      <form onSubmit={handleSaveProfile} className={`ss-card space-y-3 ${enter.cardClass}`} style={enter.cardStyle(1)}>
        <div>
          <label className="block ss-label mb-1">Name</label>
          <input
            type="text"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="ss-input w-full"
          />
        </div>

        <div className="pt-2 border-t border-line">
          <div className="ss-label mb-2">Change Password (optional)</div>
          <div className="space-y-2">
            <input
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              placeholder="Current password"
              className="ss-input w-full"
            />
            <input
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="New password (min 6 chars)"
              className="ss-input w-full"
            />
          </div>
        </div>

        {msg && <div className="text-xs text-ok bg-ok-bg border border-ok/25 rounded-ctl p-2.5">{msg}</div>}
        {err && <div className="text-xs text-bad bg-bad-bg border border-bad/25 rounded-ctl p-2.5">{err}</div>}

        <ActionButton
          type="submit"
          loading={saving}
          successTrigger={saveTick}
          successLabel="Saved"
          shakeTrigger={shakeTick}
          className="w-full"
        >
          Save Profile
        </ActionButton>
      </form>

      <div className={`ss-card space-y-2 ${enter.cardClass}`} style={enter.cardStyle(2)}>
        <div className="ss-label">API Server URL</div>
        <div className="flex gap-2">
          <input
            type="url"
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
            className="ss-input flex-1 text-xs"
          />
          <ActionButton
            type="button"
            variant="secondary"
            onClick={() => void handleUpdateUrl()}
            successTrigger={urlTick}
            successLabel="Saved"
            className="shrink-0"
          >
            Update
          </ActionButton>
        </div>
      </div>
    </div>
  );
}
