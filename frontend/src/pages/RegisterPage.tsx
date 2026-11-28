import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Moon, Sun, UserPlus } from "lucide-react";
import { ApiError } from "../api/client";
import { ActionButton } from "../components/ActionButton";
import { Badge } from "../components/Badge";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import { useFirstEnter } from "../lib/motion";

export function RegisterPage() {
  const { register } = useAuth();
  const { resolvedTheme, toggleTheme } = useTheme();
  const navigate = useNavigate();

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [shakeTick, setShakeTick] = useState(0);
  const enter = useFirstEnter(true);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await register(name.trim(), email.trim(), password);
      navigate("/restaurants");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Registration failed.");
      setShakeTick((k) => k + 1);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-bg text-text flex justify-center">
      <div className="w-full max-w-[430px] min-h-screen bg-bg border-x border-line p-4 flex flex-col justify-between">
        <div className="space-y-4">
          <div className={`mt-2 ${enter.cardClass}`} style={enter.cardStyle(0)}>
            <div className="flex items-center justify-between gap-2 mb-3">
              <Badge tone="brand" className="text-[11px] py-1 px-2.5">
                <UserPlus className="w-3.5 h-3.5" />
                Owner Registration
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
            <h1 className="ss-page-title">Create Owner Account</h1>
            <p className="text-xs text-muted mt-1">
              Sign up to create your restaurants, items, managers, and staff.
            </p>
          </div>

          <form onSubmit={handleSubmit} className={`ss-card space-y-3.5 ${enter.cardClass}`} style={enter.cardStyle(1)}>
            <div>
              <label className="block ss-label mb-1">Full Name</label>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Aarav Sharma"
                className="ss-input w-full"
              />
            </div>

            <div>
              <label className="block ss-label mb-1">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="aarav@biryanihouse.in"
                className="ss-input w-full"
              />
            </div>

            <div>
              <label className="block ss-label mb-1">Password (min 6 chars)</label>
              <input
                type="password"
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="StrongPassword123!"
                className="ss-input w-full"
              />
            </div>

            {error && (
              <div className="text-xs text-bad bg-bad-bg border border-bad/25 rounded-ctl p-2.5 ss-shake">
                {error}
              </div>
            )}

            <ActionButton type="submit" loading={busy} shakeTrigger={shakeTick} className="w-full text-sm">
              Register as Owner
            </ActionButton>
          </form>

          <div className="text-center text-xs text-muted">
            Already have an account?{" "}
            <Link to="/login" className="text-brand font-semibold underline">
              Sign in
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
