import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { CheckCircle2, Server, ShieldCheck, Wifi, XCircle } from "lucide-react";
import { api, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { Role } from "../types";

export function LoginPage() {
  const { login, apiBaseUrl, updateApiBaseUrl, mockMode, toggleMockMode } = useAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState("demo.owner@smartstock.app");
  const [password, setPassword] = useState("DemoOwner123!");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [serverDraft, setServerDraft] = useState(apiBaseUrl);
  const [serverSaved, setServerSaved] = useState(false);
  const [testingConn, setTestingConn] = useState(false);
  const [connStatus, setConnStatus] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    setServerDraft(apiBaseUrl);
  }, [apiBaseUrl]);

  const routeAfterLogin = (role: Role) => {
    if (role === "owner") navigate("/overview");
    else if (role === "manager") navigate("/predictions");
    else navigate("/entry");
  };

  const persistDraftIfChanged = async () => {
    const trimmed = serverDraft.trim().replace(/\/+$/, "");
    if (trimmed && trimmed !== apiBaseUrl) {
      await updateApiBaseUrl(trimmed);
    }
    return trimmed || apiBaseUrl;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await persistDraftIfChanged();
      const user = await login(email.trim(), password);
      routeAfterLogin(user.role);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to connect to server.");
    } finally {
      setBusy(false);
    }
  };

  const quickMockFill = (role: Role) => {
    if (role === "owner") {
      setEmail("demo.owner@smartstock.app");
      setPassword("DemoOwner123!");
    } else if (role === "manager") {
      setEmail("demo.manager@smartstock.app");
      setPassword("DemoManager123!");
    } else {
      setEmail("demo.staff1@smartstock.app");
      setPassword("DemoStaff123!");
    }
  };

  const handleSaveServer = async () => {
    const target = serverDraft.trim().replace(/\/+$/, "");
    if (!target) return;
    await updateApiBaseUrl(target);
    setServerDraft(target);
    setServerSaved(true);
    setConnStatus(null);
    setTimeout(() => setServerSaved(false), 2000);
  };

  const handleTestConnection = async () => {
    setTestingConn(true);
    setConnStatus(null);
    try {
      const target = await persistDraftIfChanged();
      const res = await api.testHealth(target);
      if (res.ok) {
        setConnStatus({
          ok: true,
          text: `OK (${res.url} · status: ${res.status}, db: ${res.db})`,
        });
      } else {
        setConnStatus({
          ok: false,
          text: `Failed (${res.url}: ${res.error || "unreachable"})`,
        });
      }
    } finally {
      setTestingConn(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 flex justify-center">
      <div className="w-full max-w-[430px] min-h-screen bg-white border-x border-slate-200 p-5 flex flex-col justify-between">
        <div>
          <div className="mt-4 mb-5">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-semibold mb-3">
              <ShieldCheck className="w-3.5 h-3.5" />
              SmartStock AI
            </div>
            <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Kitchen Stock Sign In</h1>
            <p className="text-sm text-slate-500 mt-1">
              Daily stock entry, ML demand &amp; waste forecasts, and smart ordering.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@restaurant.com"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Password</label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
              />
            </div>

            {error && (
              <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-3">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={busy}
              className="w-full py-3 rounded-xl bg-emerald-600 text-white font-semibold text-sm hover:bg-emerald-700 disabled:opacity-60 transition"
            >
              {busy ? "Signing in..." : "Sign in"}
            </button>
          </form>

          <div className="mt-4 text-center text-xs text-slate-600">
            New restaurant owner?{" "}
            <Link to="/register" className="text-emerald-700 font-semibold underline">
              Create Owner Account
            </Link>
          </div>

          {/* Demo credential helper */}
          <div className="mt-5 p-3 rounded-xl bg-slate-50 border border-slate-200">
            <div className="text-[11px] font-semibold text-slate-600 uppercase tracking-wide mb-2">
              Quick Demo Role Fill
            </div>
            <div className="grid grid-cols-3 gap-2">
              {(["owner", "manager", "staff"] as Role[]).map((r) => (
                <button
                  key={r}
                  type="button"
                  onClick={() => quickMockFill(r)}
                  className="py-1.5 px-2 rounded-lg border border-slate-300 bg-white text-xs font-medium capitalize text-slate-700 hover:bg-slate-100"
                >
                  {r}
                </button>
              ))}
            </div>
          </div>

          {/* Always-visible API Base URL & Test Connection for Web & Capacitor APK */}
          <div className="mt-4 border border-slate-200 rounded-xl p-3.5 space-y-2.5 bg-slate-50/70">
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                <Server className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                Server Address
              </span>
              <span className="text-[11px] text-slate-500 truncate max-w-[210px]" title={apiBaseUrl}>
                {apiBaseUrl}
              </span>
            </div>

            <div className="flex gap-2">
              <input
                type="url"
                value={serverDraft}
                onChange={(e) => {
                  setServerDraft(e.target.value);
                  setConnStatus(null);
                }}
                placeholder="http://192.168.1.100:5000"
                className="flex-1 min-w-0 rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-emerald-500"
              />
              <button
                type="button"
                onClick={handleSaveServer}
                className="px-3 py-2 rounded-lg bg-slate-900 text-white text-xs font-semibold shrink-0"
              >
                Save
              </button>
            </div>

            <div className="flex items-center justify-between gap-2">
              <button
                type="button"
                onClick={handleTestConnection}
                disabled={testingConn}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-60"
              >
                <Wifi className="w-3.5 h-3.5 text-emerald-600" />
                {testingConn ? "Testing..." : "Test connection"}
              </button>
              {serverSaved && (
                <span className="text-[11px] font-medium text-emerald-700">Saved to device</span>
              )}
            </div>

            {connStatus && (
              <div
                className={`text-xs rounded-lg px-2.5 py-2 flex items-center gap-1.5 border ${
                  connStatus.ok
                    ? "bg-emerald-50 text-emerald-800 border-emerald-200"
                    : "bg-rose-50 text-rose-800 border-rose-200"
                }`}
              >
                {connStatus.ok ? (
                  <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                ) : (
                  <XCircle className="w-3.5 h-3.5 shrink-0" />
                )}
                <span className="break-all">{connStatus.text}</span>
              </div>
            )}

            {import.meta.env.VITE_ENABLE_MOCKS === "true" && (
              <label className="flex items-center justify-between text-xs text-slate-700 pt-1">
                <span>Use frozen-contract mock JSON</span>
                <input
                  type="checkbox"
                  checked={mockMode}
                  onChange={(e) => void toggleMockMode(e.target.checked)}
                  className="h-4 w-4 accent-emerald-600"
                />
              </label>
            )}
          </div>
        </div>

        <div className="text-[11px] text-center text-slate-400 pt-6">
          SmartStock AI · Multi-restaurant Inventory
        </div>
      </div>
    </div>
  );
}
