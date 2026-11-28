import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { CheckCircle2, Moon, Server, ShieldCheck, Sun, Wifi, XCircle } from "lucide-react";
import { api, ApiError } from "../api/client";
import { ActionButton } from "../components/ActionButton";
import { Badge } from "../components/Badge";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import { useFirstEnter } from "../lib/motion";
import type { Role } from "../types";

export function LoginPage() {
  const { login, apiBaseUrl, updateApiBaseUrl, mockMode, toggleMockMode } = useAuth();
  const { resolvedTheme, toggleTheme } = useTheme();
  const navigate = useNavigate();

  const isDemoMode = import.meta.env.VITE_DEMO_MODE === "true";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [shakeTick, setShakeTick] = useState(0);

  const [serverDraft, setServerDraft] = useState(apiBaseUrl);
  const [serverSaveTick, setServerSaveTick] = useState(0);
  const [testingConn, setTestingConn] = useState(false);
  const [connStatus, setConnStatus] = useState<{ ok: boolean; text: string } | null>(null);
  const enter = useFirstEnter(true);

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
      setShakeTick((k) => k + 1);
    } finally {
      setBusy(false);
    }
  };

  const quickMockFill = (role: Role) => {
    if (!isDemoMode) return;
    if (role === "owner") {
      setEmail(import.meta.env.VITE_DEMO_OWNER_EMAIL || "");
      setPassword(import.meta.env.VITE_DEMO_OWNER_PASSWORD || "");
    } else if (role === "manager") {
      setEmail(import.meta.env.VITE_DEMO_MANAGER_EMAIL || "");
      setPassword(import.meta.env.VITE_DEMO_MANAGER_PASSWORD || "");
    } else {
      setEmail(import.meta.env.VITE_DEMO_STAFF_EMAIL || "");
      setPassword(import.meta.env.VITE_DEMO_STAFF_PASSWORD || "");
    }
  };

  const handleSaveServer = async () => {
    const target = serverDraft.trim().replace(/\/+$/, "");
    if (!target) return;
    await updateApiBaseUrl(target);
    setServerDraft(target);
    setServerSaveTick((k) => k + 1);
    setConnStatus(null);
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
    <div className="min-h-screen bg-bg text-text flex justify-center">
      <div className="w-full max-w-[430px] min-h-screen bg-bg border-x border-line p-4 flex flex-col justify-between">
        <div className="space-y-4">
          <div className={`mt-2 ${enter.cardClass}`} style={enter.cardStyle(0)}>
            <div className="flex items-center justify-between gap-2 mb-3">
              <Badge tone="brand" className="text-[11px] py-1 px-2.5">
                <ShieldCheck className="w-3.5 h-3.5" />
                SmartStock AI
              </Badge>
              <button
                type="button"
                onClick={toggleTheme}
                aria-label={resolvedTheme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
                className="p-2 rounded-ctl border border-line bg-card text-text hover:bg-bg min-h-[38px] min-w-[38px] flex items-center justify-center"
              >
                {resolvedTheme === "dark" ? <Sun className="w-4 h-4 text-warn" /> : <Moon className="w-4 h-4 text-muted" />}
              </button>
            </div>
            <h1 className="ss-page-title">Kitchen Stock Sign In</h1>
            <p className="text-xs text-muted mt-1">
              Daily stock entry, ML demand &amp; waste forecasts, and smart ordering.
            </p>
          </div>

          <form onSubmit={handleSubmit} className={`ss-card space-y-3.5 ${enter.cardClass}`} style={enter.cardStyle(1)}>
            <div>
              <label className="block ss-label mb-1">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@restaurant.com"
                className="ss-input w-full"
              />
            </div>

            <div>
              <label className="block ss-label mb-1">Password</label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="ss-input w-full"
              />
            </div>

            {error && (
              <div className="text-xs text-bad bg-bad-bg border border-bad/25 rounded-ctl p-2.5 ss-shake">
                {error}
              </div>
            )}

            <ActionButton type="submit" loading={busy} shakeTrigger={shakeTick} className="w-full text-sm">
              Sign in
            </ActionButton>
          </form>

          <div className="text-center text-xs text-muted">
            New restaurant owner?{" "}
            <Link to="/register" className="text-brand font-semibold underline">
              Create Owner Account
            </Link>
          </div>

          {isDemoMode && (
            <div className={`ss-card space-y-2 ${enter.cardClass}`} style={enter.cardStyle(2)}>
              <div className="ss-label uppercase tracking-wide">Quick Demo Role Fill</div>
              <div className="grid grid-cols-3 gap-2">
                {(["owner", "manager", "staff"] as Role[]).map((r) => (
                  <button
                    key={r}
                    type="button"
                    onClick={() => quickMockFill(r)}
                    className="ss-btn ss-btn-secondary text-xs capitalize"
                  >
                    {r}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className={`ss-card space-y-2.5 ${enter.cardClass}`} style={enter.cardStyle(3)}>
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 ss-card-title text-xs">
                <Server className="w-3.5 h-3.5 text-brand shrink-0" />
                Server Address
              </span>
              <span className="text-[11px] text-muted truncate max-w-[200px]" title={apiBaseUrl}>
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
                className="ss-input flex-1 min-w-0 text-xs"
              />
              <ActionButton
                type="button"
                variant="secondary"
                onClick={handleSaveServer}
                successTrigger={serverSaveTick}
                successLabel="Saved"
                className="shrink-0"
              >
                Save
              </ActionButton>
            </div>

            <div className="flex items-center justify-between gap-2">
              <ActionButton
                type="button"
                variant="secondary"
                onClick={handleTestConnection}
                loading={testingConn}
                icon={<Wifi className="w-3.5 h-3.5 text-brand" />}
              >
                Test connection
              </ActionButton>
            </div>

            {connStatus && (
              <div
                className={`text-xs rounded-ctl px-2.5 py-2 flex items-center gap-1.5 border ${
                  connStatus.ok
                    ? "bg-ok-bg text-ok border-ok/25"
                    : "bg-bad-bg text-bad border-bad/25"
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
              <label className="flex items-center justify-between text-xs text-muted pt-1">
                <span>Use frozen-contract mock JSON</span>
                <input
                  type="checkbox"
                  checked={mockMode}
                  onChange={(e) => void toggleMockMode(e.target.checked)}
                  className="h-4 w-4 accent-brand"
                />
              </label>
            )}
          </div>
        </div>

        <div className="text-[11px] text-center text-muted pt-6">
          SmartStock AI · Multi-restaurant Inventory
        </div>
      </div>
    </div>
  );
}
