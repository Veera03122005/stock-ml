import React, { useState } from "react";
import { api, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";

export function ProfilePage() {
  const { user, refreshSession, apiBaseUrl, updateApiBaseUrl } = useAuth();
  const [name, setName] = useState(user?.name || "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [baseUrl, setBaseUrl] = useState(apiBaseUrl);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    setErr(null);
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
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to update profile.");
    }
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-bold text-slate-900">Profile &amp; Password</h1>
        <p className="text-xs text-slate-500">
          Signed in as <span className="font-semibold">{user?.email}</span> ({user?.role})
        </p>
      </div>

      <form onSubmit={handleSaveProfile} className="bg-white border border-slate-200 rounded-2xl p-4 space-y-3">
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Name</label>
          <input
            type="text"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div className="pt-2 border-t border-slate-100">
          <div className="text-xs font-semibold text-slate-700 mb-2">Change Password (optional)</div>
          <div className="space-y-2">
            <input
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              placeholder="Current password"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="New password (min 6 chars)"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
        </div>

        {msg && <div className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-xl p-2.5">{msg}</div>}
        {err && <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-2.5">{err}</div>}

        <button
          type="submit"
          className="w-full py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700"
        >
          Save Profile
        </button>
      </form>

      <div className="bg-white border border-slate-200 rounded-2xl p-4 space-y-2">
        <div className="text-xs font-semibold text-slate-700">API Server URL</div>
        <div className="flex gap-2">
          <input
            type="url"
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
            className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-xs"
          />
          <button
            type="button"
            onClick={() => void updateApiBaseUrl(baseUrl)}
            className="px-3 py-2 rounded-xl bg-slate-900 text-white text-xs font-semibold"
          >
            Update
          </button>
        </div>
      </div>
    </div>
  );
}
