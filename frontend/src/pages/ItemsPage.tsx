import React, { useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { api, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { Item } from "../types";

export function ItemsPage() {
  const { selectedRid } = useAuth();
  const [items, setItems] = useState<Item[]>([]);
  const [name, setName] = useState("");
  const [unit, setUnit] = useState<"kg" | "L" | "pcs">("kg");
  const [shelf, setShelf] = useState("1");
  const [gap, setGap] = useState("1");
  const [cost, setCost] = useState("240");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    if (!selectedRid) return;
    try {
      const res = await api.listItems(selectedRid, true);
      setItems(res.items);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Failed to load items.");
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
      await api.createItem(selectedRid, {
        name: name.trim(),
        unit,
        shelf_life_days: parseInt(shelf, 10),
        delivery_gap_days: parseInt(gap, 10),
        cost_per_unit: parseFloat(cost),
      });
      setName("");
      setMsg("Item added.");
      await load();
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to create item.");
    }
  };

  const toggleActive = async (item: Item) => {
    if (!selectedRid) return;
    await api.updateItem(selectedRid, item.id, { is_active: !item.is_active });
    await load();
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-bold text-slate-900">Items &amp; Costs</h1>
        <p className="text-xs text-slate-500">Define unit, shelf life, delivery gap, and cost per unit.</p>
      </div>

      <form onSubmit={handleCreate} className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-2.5">
        <div className="text-xs font-bold text-slate-800">Add New Item</div>
        <div className="grid grid-cols-2 gap-2">
          <input
            type="text"
            required
            placeholder="Item name (e.g. Chicken)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="col-span-2 rounded-xl border border-slate-300 px-3 py-2 text-sm"
          />
          <label className="text-[11px] font-medium text-slate-600">
            Unit
            <select
              value={unit}
              onChange={(e) => setUnit(e.target.value as "kg" | "L" | "pcs")}
              className="mt-0.5 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm bg-white"
            >
              <option value="kg">kg</option>
              <option value="L">L</option>
              <option value="pcs">pcs</option>
            </select>
          </label>
          <label className="text-[11px] font-medium text-slate-600">
            Cost / unit (₹)
            <input
              type="number"
              step="0.1"
              min="0"
              required
              value={cost}
              onChange={(e) => setCost(e.target.value)}
              className="mt-0.5 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </label>
          <label className="text-[11px] font-medium text-slate-600">
            Shelf life (days)
            <input
              type="number"
              min="1"
              required
              value={shelf}
              onChange={(e) => setShelf(e.target.value)}
              className="mt-0.5 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </label>
          <label className="text-[11px] font-medium text-slate-600">
            Delivery gap (days)
            <input
              type="number"
              min="1"
              required
              value={gap}
              onChange={(e) => setGap(e.target.value)}
              className="mt-0.5 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </label>
        </div>

        {msg && <div className="text-xs text-emerald-700">{msg}</div>}
        {err && <div className="text-xs text-rose-700">{err}</div>}

        <button
          type="submit"
          className="w-full py-2.5 rounded-xl bg-emerald-600 text-white text-xs font-semibold flex items-center justify-center gap-1.5"
        >
          <Plus className="w-4 h-4" /> Add Item
        </button>
      </form>

      <div className="space-y-2">
        {items.map((it) => (
          <div key={it.id} className="bg-white border border-slate-200 rounded-2xl p-3 flex items-center justify-between gap-2">
            <div>
              <div className="font-semibold text-sm text-slate-900">
                {it.name} <span className="text-xs font-normal text-slate-500">({it.unit})</span>
              </div>
              <div className="text-xs text-slate-600">
                Shelf {it.shelf_life_days}d · Gap {it.delivery_gap_days}d
                {it.cost_per_unit !== undefined ? ` · ₹${it.cost_per_unit}/${it.unit}` : ""}
              </div>
            </div>
            <button
              type="button"
              onClick={() => void toggleActive(it)}
              className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold border ${
                it.is_active ? "bg-emerald-50 border-emerald-200 text-emerald-700" : "bg-slate-100 border-slate-300 text-slate-600"
              }`}
            >
              {it.is_active ? "Active" : "Inactive"}
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
