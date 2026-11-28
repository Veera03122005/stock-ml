import React, { useEffect, useState } from "react";
import { Pencil, Plus, Save, Truck, X } from "lucide-react";
import { api, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { Item, Supplier } from "../types";

export function ItemsPage() {
  const { selectedRid } = useAuth();
  const [items, setItems] = useState<Item[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [name, setName] = useState("");
  const [unit, setUnit] = useState<"kg" | "L" | "pcs">("kg");
  const [shelf, setShelf] = useState("1");
  const [gap, setGap] = useState("1");
  const [cost, setCost] = useState("240");
  const [supplierId, setSupplierId] = useState<string>("");

  const [supName, setSupName] = useState("");
  const [supPhone, setSupPhone] = useState("");
  const [editingSupId, setEditingSupId] = useState<number | null>(null);
  const [editSupName, setEditSupName] = useState("");
  const [editSupPhone, setEditSupPhone] = useState("");
  const [editSupNotes, setEditSupNotes] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    if (!selectedRid) return;
    try {
      const [itemRes, supRes] = await Promise.all([
        api.listItems(selectedRid, true),
        api.listSuppliers(selectedRid, false),
      ]);
      setItems(itemRes.items);
      setSuppliers(supRes.suppliers);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Failed to load items.");
    }
  };

  useEffect(() => {
    void load();
  }, [selectedRid]);

  const handleCreateSupplier = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedRid || !supName.trim()) return;
    setErr(null);
    setMsg(null);
    try {
      await api.createSupplier(selectedRid, {
        name: supName.trim(),
        phone: supPhone.trim() || undefined,
      });
      setSupName("");
      setSupPhone("");
      setMsg("Supplier added.");
      await load();
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to create supplier.");
    }
  };

  const startEditSupplier = (s: Supplier) => {
    setEditingSupId(s.id);
    setEditSupName(s.name);
    setEditSupPhone(s.whatsapp_phone || s.phone || "");
    setEditSupNotes(s.notes || "");
    setErr(null);
    setMsg(null);
  };

  const handleSaveSupplier = async (sid: number) => {
    if (!selectedRid || !editSupName.trim()) return;
    setErr(null);
    setMsg(null);
    try {
      const cleanedPhone = editSupPhone.trim();
      await api.updateSupplier(selectedRid, sid, {
        name: editSupName.trim(),
        phone: cleanedPhone || null,
        whatsapp_phone: cleanedPhone || null,
        notes: editSupNotes.trim() || null,
      });
      setEditingSupId(null);
      setMsg("Supplier updated.");
      await load();
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to update supplier.");
    }
  };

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
        supplier_id: supplierId ? Number(supplierId) : null,
      });
      setName("");
      setSupplierId("");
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

  const changeItemSupplier = async (item: Item, nextSid: string) => {
    if (!selectedRid) return;
    await api.updateItem(selectedRid, item.id, {
      supplier_id: nextSid ? Number(nextSid) : null,
    });
    await load();
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-bold text-slate-900">Items, Costs &amp; Suppliers</h1>
        <p className="text-xs text-slate-500">Define unit, shelf life, delivery gap, cost per unit, and optional supplier.</p>
      </div>

      {/* Suppliers Section */}
      <div className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-3">
        <div className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
          <Truck className="w-4 h-4 text-emerald-600" />
          Suppliers ({suppliers.length})
        </div>

        {suppliers.length > 0 && (
          <div className="space-y-2">
            {suppliers.map((s) =>
              editingSupId === s.id ? (
                <div key={s.id} className="rounded-xl border border-emerald-300 bg-emerald-50/40 p-2.5 space-y-2">
                  <input
                    type="text"
                    value={editSupName}
                    onChange={(e) => setEditSupName(e.target.value)}
                    placeholder="Supplier name"
                    className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                  />
                  <input
                    type="tel"
                    value={editSupPhone}
                    onChange={(e) => setEditSupPhone(e.target.value)}
                    placeholder="Phone with country code (e.g. +91 7093348727)"
                    className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                  />
                  <input
                    type="text"
                    value={editSupNotes}
                    onChange={(e) => setEditSupNotes(e.target.value)}
                    placeholder="Notes (optional)"
                    className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                  />
                  <div className="flex gap-1.5">
                    <button
                      type="button"
                      onClick={() => void handleSaveSupplier(s.id)}
                      className="flex-1 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold flex items-center justify-center gap-1 hover:bg-emerald-700"
                    >
                      <Save className="w-3.5 h-3.5" /> Save
                    </button>
                    <button
                      type="button"
                      onClick={() => setEditingSupId(null)}
                      className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-700 text-xs font-semibold flex items-center gap-1 hover:bg-slate-50"
                    >
                      <X className="w-3.5 h-3.5" /> Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <div key={s.id} className="flex items-center justify-between gap-2 rounded-xl border border-slate-200 px-3 py-2">
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-slate-900 truncate">{s.name}</div>
                    <div className="text-[11px] text-slate-500">
                      {s.whatsapp_phone || s.phone || "No phone"}
                      {s.notes ? ` · ${s.notes}` : ""}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => startEditSupplier(s)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-300 bg-white text-[11px] font-semibold text-slate-700 hover:bg-slate-50 shrink-0"
                  >
                    <Pencil className="w-3 h-3" /> Edit
                  </button>
                </div>
              ),
            )}
          </div>
        )}

        <form onSubmit={handleCreateSupplier} className="space-y-2 pt-2 border-t border-slate-100">
          <div className="text-[11px] font-semibold text-slate-600">Add New Supplier</div>
          <div className="grid grid-cols-2 gap-2">
            <input
              type="text"
              required
              placeholder="Supplier name"
              value={supName}
              onChange={(e) => setSupName(e.target.value)}
              className="rounded-xl border border-slate-300 px-3 py-1.5 text-xs"
            />
            <input
              type="tel"
              placeholder="WhatsApp / Phone"
              value={supPhone}
              onChange={(e) => setSupPhone(e.target.value)}
              className="rounded-xl border border-slate-300 px-3 py-1.5 text-xs"
            />
          </div>
          <button
            type="submit"
            className="w-full py-2 rounded-xl border border-emerald-300 bg-emerald-50 text-emerald-800 text-xs font-semibold flex items-center justify-center gap-1.5 hover:bg-emerald-100"
          >
            <Plus className="w-3.5 h-3.5" /> Add Supplier
          </button>
        </form>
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
          <label className="col-span-2 text-[11px] font-medium text-slate-600">
            Supplier (optional)
            <select
              value={supplierId}
              onChange={(e) => setSupplierId(e.target.value)}
              className="mt-0.5 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm bg-white"
            >
              <option value="">No supplier set</option>
              {suppliers.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} {s.phone ? `(${s.phone})` : ""}
                </option>
              ))}
            </select>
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
          <div key={it.id} className="bg-white border border-slate-200 rounded-2xl p-3 space-y-2">
            <div className="flex items-center justify-between gap-2">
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
            <label className="flex items-center justify-between gap-2 text-[11px] text-slate-600 pt-1 border-t border-slate-100">
              <span>Supplier</span>
              <select
                value={it.supplier_id ?? ""}
                onChange={(e) => void changeItemSupplier(it, e.target.value)}
                className="rounded-lg border border-slate-300 px-2 py-1 text-xs bg-white text-slate-800"
              >
                <option value="">No supplier set</option>
                {suppliers.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </label>
          </div>
        ))}
      </div>
    </div>
  );
}
