import React, { useEffect, useState } from "react";
import { UserPlus } from "lucide-react";
import { api, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { User } from "../types";

export function PeoplePage() {
  const { selectedRid, user } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"manager" | "staff">("staff");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const isOwner = user?.role === "owner";

  const load = async () => {
    if (!selectedRid) return;
    try {
      const res = await api.listUsers(selectedRid);
      setUsers(res.users);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Failed to load people.");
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
      await load();
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to create user.");
    }
  };

  const toggleActive = async (target: User) => {
    await api.patchUser(target.id, { is_active: !target.is_active });
    await load();
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-bold text-slate-900">{isOwner ? "People (Managers & Staff)" : "Staff"}</h1>
        <p className="text-xs text-slate-500">
          {isOwner ? "Create managers or staff for this restaurant." : "Create and manage staff for your restaurant."}
        </p>
      </div>

      <form onSubmit={handleCreate} className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-2.5">
        <div className="text-xs font-bold text-slate-800">Add Member</div>
        <input
          type="text"
          required
          placeholder="Full name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
        />
        <input
          type="email"
          required
          placeholder="Email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
        />
        <div className="grid grid-cols-2 gap-2">
          <input
            type="password"
            required
            minLength={6}
            placeholder="Password (min 6)"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
          />
          {isOwner ? (
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as "manager" | "staff")}
              className="rounded-xl border border-slate-300 px-3 py-2 text-sm bg-white"
            >
              <option value="staff">Staff</option>
              <option value="manager">Manager</option>
            </select>
          ) : (
            <div className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-600">
              Role: Staff
            </div>
          )}
        </div>

        {msg && <div className="text-xs text-emerald-700">{msg}</div>}
        {err && <div className="text-xs text-rose-700">{err}</div>}

        <button
          type="submit"
          className="w-full py-2.5 rounded-xl bg-emerald-600 text-white text-xs font-semibold flex items-center justify-center gap-1.5"
        >
          <UserPlus className="w-4 h-4" /> Add {isOwner ? role : "staff"}
        </button>
      </form>

      <div className="space-y-2">
        {users.map((u) => (
          <div key={u.id} className="bg-white border border-slate-200 rounded-2xl p-3 flex items-center justify-between gap-2">
            <div className="min-w-0">
              <div className="font-semibold text-sm text-slate-900 truncate">{u.name}</div>
              <div className="text-xs text-slate-500 truncate">{u.email}</div>
              <span className="inline-block mt-1 text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">
                {u.role}
              </span>
            </div>
            <button
              type="button"
              onClick={() => void toggleActive(u)}
              className={`shrink-0 px-2.5 py-1.5 rounded-xl text-xs font-semibold border ${
                u.is_active ? "bg-emerald-50 border-emerald-200 text-emerald-700" : "bg-rose-50 border-rose-200 text-rose-700"
              }`}
            >
              {u.is_active ? "Active" : "Deactivated"}
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
