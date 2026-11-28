import React, { useEffect, useState } from "react";
import { Pencil, Plus, Save, Truck, X } from "lucide-react";
import { api, ApiError } from "../api/client";
import { ActionButton } from "../components/ActionButton";
import { Badge } from "../components/Badge";
import { SkeletonCards } from "../components/Skeleton";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { useFirstEnter } from "../lib/motion";
import type { Item, Supplier } from "../types";

export function ItemsPage() {
  const { selectedRid } = useAuth();
  const { showToast } = useToast();
  const [items, setItems] = useState<Item[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [loading, setLoading] = useState(true);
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
  const [savingSup, setSavingSup] = useState(false);
  const [addingSup, setAddingSup] = useState(false);
  const [addingItem, setAddingItem] = useState(false);
  const [addSupTick, setAddSupTick] = useState(0);
  const [addItemTick, setAddItemTick] = useState(0);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const enter = useFirstEnter(!loading);

  const load = async () => {
    if (!selectedRid) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const [itemRes, supRes] = await Promise.all([
        api.listItems(selectedRid, true),
        api.listSuppliers(selectedRid, false),
      ]);
      setItems(itemRes.items);
      setSuppliers(supRes.suppliers);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Failed to load items.");
    } finally {
      setLoading(false);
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
    setAddingSup(true);
    try {
      await api.createSupplier(selectedRid, {
        name: supName.trim(),
        phone: supPhone.trim() || undefined,
      });
      setSupName("");
      setSupPhone("");
      setMsg("Supplier added.");
      setAddSupTick((k) => k + 1);
      showToast("Supplier added", "ok");
      await load();
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to create supplier.");
    } finally {
      setAddingSup(false);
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
    setSavingSup(true);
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
      showToast("Supplier updated", "ok");
      await load();
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to update supplier.");
    } finally {
      setSavingSup(false);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedRid) return;
    setErr(null);
    setMsg(null);
    setAddingItem(true);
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
      setAddItemTick((k) => k + 1);
      showToast("Item added", "ok");
      await load();
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to create item.");
    } finally {
      setAddingItem(false);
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
    showToast("Supplier assigned", "ok");
    await load();
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="ss-page-title">Items, Costs &amp; Suppliers</h1>
        <p className="text-xs text-muted">Define unit, shelf life, delivery gap, cost per unit, and supplier.</p>
      </div>

      {/* Suppliers Section */}
      <div style={enter.cardStyle(0)} className={`ss-card space-y-3 ${enter.cardClass}`}>
        <div className="ss-card-title flex items-center gap-1.5">
          <Truck className="w-4 h-4 text-brand shrink-0" />
          <span>Suppliers ({suppliers.length})</span>
        </div>

        {loading ? (
          <SkeletonCards count={2} lines={1} />
        ) : (
          suppliers.length > 0 && (
            <div className="space-y-2">
              {suppliers.map((s) =>
                editingSupId === s.id ? (
                  <div key={s.id} className="rounded-ctl border border-brand/40 bg-brand-soft/35 p-2.5 space-y-2">
                    <input
                      type="text"
                      value={editSupName}
                      onChange={(e) => setEditSupName(e.target.value)}
                      placeholder="Supplier name"
                      className="ss-input w-full text-xs"
                    />
                    <input
                      type="tel"
                      value={editSupPhone}
                      onChange={(e) => setEditSupPhone(e.target.value)}
                      placeholder="Phone with country code (e.g. +91 7093348727)"
                      className="ss-input w-full text-xs"
                    />
                    <input
                      type="text"
                      value={editSupNotes}
                      onChange={(e) => setEditSupNotes(e.target.value)}
                      placeholder="Notes (optional)"
                      className="ss-input w-full text-xs"
                    />
                    <div className="flex gap-2">
                      <ActionButton
                        type="button"
                        loading={savingSup}
                        onClick={() => void handleSaveSupplier(s.id)}
                        icon={<Save className="w-3.5 h-3.5" />}
                        className="flex-1 text-xs"
                      >
                        Save
                      </ActionButton>
                      <button
                        type="button"
                        onClick={() => setEditingSupId(null)}
                        className="ss-btn ss-btn-secondary text-xs"
                      >
                        <X className="w-3.5 h-3.5" /> Cancel
                      </button>
                    </div>
                  </div>
                ) : (
                  <div key={s.id} className="flex items-center justify-between gap-2 rounded-ctl border border-line bg-bg/50 px-3 py-2">
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-text truncate">{s.name}</div>
                      <div className="text-[11px] text-muted">
                        {s.whatsapp_phone || s.phone || "No phone"}
                        {s.notes ? ` · ${s.notes}` : ""}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => startEditSupplier(s)}
                      className="ss-btn ss-btn-secondary min-h-[34px] px-2.5 text-[11px] shrink-0"
                    >
                      <Pencil className="w-3 h-3" /> Edit
                    </button>
                  </div>
                ),
              )}
            </div>
          )
        )}

        <form onSubmit={handleCreateSupplier} className="space-y-2 pt-2 border-t border-line">
          <div className="ss-label">Add New Supplier</div>
          <div className="grid grid-cols-2 gap-2">
            <input
              type="text"
              required
              placeholder="Supplier name"
              value={supName}
              onChange={(e) => setSupName(e.target.value)}
              className="ss-input text-xs"
            />
            <input
              type="tel"
              placeholder="WhatsApp / Phone"
              value={supPhone}
              onChange={(e) => setSupPhone(e.target.value)}
              className="ss-input text-xs"
            />
          </div>
          <ActionButton
            type="submit"
            variant="secondary"
            loading={addingSup}
            successTrigger={addSupTick}
            successLabel="Saved"
            icon={<Plus className="w-3.5 h-3.5" />}
            className="w-full bg-brand-soft border-brand/25 text-brand text-xs"
          >
            Add Supplier
          </ActionButton>
        </form>
      </div>

      <form onSubmit={handleCreate} style={enter.cardStyle(1)} className={`ss-card space-y-2.5 ${enter.cardClass}`}>
        <div className="ss-card-title">Add New Item</div>
        <div className="grid grid-cols-2 gap-2">
          <input
            type="text"
            required
            placeholder="Item name (e.g. Chicken)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="ss-input col-span-2"
          />
          <label className="block">
            <span className="ss-label">Unit</span>
            <select
              value={unit}
              onChange={(e) => setUnit(e.target.value as "kg" | "L" | "pcs")}
              className="ss-input mt-0.5 w-full"
            >
              <option value="kg">kg</option>
              <option value="L">L</option>
              <option value="pcs">pcs</option>
            </select>
          </label>
          <label className="block">
            <span className="ss-label">Cost / unit (₹)</span>
            <input
              type="number"
              inputMode="decimal"
              step="0.1"
              min="0"
              required
              value={cost}
              onChange={(e) => setCost(e.target.value)}
              className="ss-input mt-0.5 w-full"
            />
          </label>
          <label className="block">
            <span className="ss-label">Shelf life (days)</span>
            <input
              type="number"
              inputMode="numeric"
              min="1"
              required
              value={shelf}
              onChange={(e) => setShelf(e.target.value)}
              className="ss-input mt-0.5 w-full"
            />
          </label>
          <label className="block">
            <span className="ss-label">Delivery gap (days)</span>
            <input
              type="number"
              inputMode="numeric"
              min="1"
              required
              value={gap}
              onChange={(e) => setGap(e.target.value)}
              className="ss-input mt-0.5 w-full"
            />
          </label>
          <label className="col-span-2 block">
            <span className="ss-label">Supplier (optional)</span>
            <select
              value={supplierId}
              onChange={(e) => setSupplierId(e.target.value)}
              className="ss-input mt-0.5 w-full"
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

        {msg && <div className="text-xs text-ok">{msg}</div>}
        {err && <div className="text-xs text-bad ss-shake">{err}</div>}

        <ActionButton
          type="submit"
          loading={addingItem}
          successTrigger={addItemTick}
          successLabel="Saved"
          icon={<Plus className="w-4 h-4" />}
          className="w-full"
        >
          Add Item
        </ActionButton>
      </form>

      {loading ? (
        <SkeletonCards count={3} lines={2} />
      ) : (
        <div className="space-y-2.5">
          {items.map((it, idx) => (
            <div
              key={it.id}
              style={enter.cardStyle(idx + 2)}
              className={`ss-card space-y-2 ${enter.cardClass}`}
            >
              <div className="flex items-center justify-between gap-2">
                <div>
                  <div className="ss-card-title">
                    {it.name} <span className="ss-unit">({it.unit})</span>
                  </div>
                  <div className="text-xs text-muted">
                    Shelf {it.shelf_life_days}d · Gap {it.delivery_gap_days}d
                    {it.cost_per_unit !== undefined ? ` · ₹${it.cost_per_unit}/${it.unit}` : ""}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => void toggleActive(it)}
                  className="shrink-0"
                >
                  <Badge tone={it.is_active ? "ok" : "warn"}>
                    {it.is_active ? "Active" : "Inactive"}
                  </Badge>
                </button>
              </div>
              <label className="flex items-center justify-between gap-2 text-xs text-muted pt-1.5 border-t border-line">
                <span>Supplier</span>
                <select
                  value={it.supplier_id ?? ""}
                  onChange={(e) => void changeItemSupplier(it, e.target.value)}
                  className="ss-input min-h-[34px] py-1 px-2 text-xs"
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
      )}
    </div>
  );
}
