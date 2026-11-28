import React, { useEffect, useState } from "react";
import { UserPlus } from "lucide-react";
import { api, ApiError } from "../api/client";
import { ActionButton } from "../components/ActionButton";
import { Badge } from "../components/Badge";
import { SkeletonCards } from "../components/Skeleton";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { useFirstEnter } from "../lib/motion";
import type { User } from "../types";

export function PeoplePage() {
  const { selectedRid, user } = useAuth();
  const { showToast } = useToast();
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"manager" | "staff">("staff");
  const [creating, setCreating] = useState(false);
  const [addTick, setAddTick] = useState(0);
  const [shakeTick, setShakeTick] = useState(0);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const enter = useFirstEnter(!loading);

  const isOwner = user?.role === "owner";

  const load = async () => {
    if (!selectedRid) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const res = await api.listUsers(selectedRid);
      setUsers(res.users);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Failed to load people.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [selectedRid]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedRid) return;
    setErr(null);
    setMsg(null);
    setCreating(true);
    try {
      await api.createUser(selectedRid, {
        name: name.trim(),
        email: email.trim(),
        password,
        role: isOwner ? role : "staff",
      });
      setName("");
      setEmail("");
      setPassword("");
      setMsg("User added to restaurant.");
      setAddTick((k) => k + 1);
      showToast("Team member added", "ok");
      await load();
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to create user.");
      setShakeTick((k) => k + 1);
    } finally {
      setCreating(false);
    }
  };

  const toggleActive = async (target: User) => {
    await api.patchUser(target.id, { is_active: !target.is_active });
    showToast(`${target.name} ${target.is_active ? "deactivated" : "activated"}`, "info");
    await load();
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="ss-page-title">{isOwner ? "People (Managers & Staff)" : "Staff"}</h1>
        <p className="text-xs text-muted">
          {isOwner ? "Create managers or staff for this restaurant." : "Create and manage staff for your restaurant."}
        </p>
      </div>

      <form onSubmit={handleCreate} style={enter.cardStyle(0)} className={`ss-card space-y-2.5 ${enter.cardClass}`}>
        <div className="ss-card-title">Add Member</div>
        <input
          type="text"
          required
          placeholder="Full name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="ss-input w-full"
        />
        <input
          type="email"
          required
          placeholder="Email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="ss-input w-full"
        />
        <div className="grid grid-cols-2 gap-2">
          <input
            type="password"
            required
            minLength={6}
            placeholder="Password (min 6)"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="ss-input"
          />
          {isOwner ? (
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as "manager" | "staff")}
              className="ss-input"
            >
              <option value="staff">Staff</option>
              <option value="manager">Manager</option>
            </select>
          ) : (
            <div className="ss-input flex items-center text-muted">Role: Staff</div>
          )}
        </div>

        {msg && <div className="text-xs text-ok">{msg}</div>}
        {err && <div className="text-xs text-bad ss-shake">{err}</div>}

        <ActionButton
          type="submit"
          loading={creating}
          successTrigger={addTick}
          successLabel="Saved"
          shakeTrigger={shakeTick}
          icon={<UserPlus className="w-4 h-4" />}
          className="w-full"
        >
          Add {isOwner ? role : "staff"}
        </ActionButton>
      </form>

      {loading ? (
        <SkeletonCards count={3} lines={1} />
      ) : (
        <div className="space-y-2.5">
          {users.map((u, idx) => (
            <div
              key={u.id}
              style={enter.cardStyle(idx + 1)}
              className={`ss-card flex items-center justify-between gap-2 ${enter.cardClass}`}
            >
              <div className="min-w-0 space-y-1">
                <div className="ss-card-title truncate">{u.name}</div>
                <div className="text-xs text-muted truncate">{u.email}</div>
                <Badge tone={u.role === "manager" ? "warn" : "info"}>{u.role}</Badge>
              </div>
              <button
                type="button"
                onClick={() => void toggleActive(u)}
                className="shrink-0"
              >
                <Badge tone={u.is_active ? "ok" : "bad"}>
                  {u.is_active ? "Active" : "Deactivated"}
                </Badge>
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
