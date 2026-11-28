import React, { useEffect, useState } from "react";
import { CheckCircle2, Copy, Loader2, MessageCircle, Send, ShoppingCart, Sparkles, Truck } from "lucide-react";
import { api, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { formatQty } from "../lib/format";
import type {
  InsightsResponse,
  OrderMessageGroup,
  OrdersResponse,
  PurchaseOrderRecord,
} from "../types";

function tomorrowIso() {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  return d.toISOString().slice(0, 10);
}

export function OrdersPage() {
  const { selectedRid, selectedRestaurant, user } = useAuth();
  const [forDate, setForDate] = useState(tomorrowIso);
  const [ordersData, setOrdersData] = useState<OrdersResponse | null>(null);
  const [insights, setInsights] = useState<InsightsResponse | null>(null);
  const [showSendPanel, setShowSendPanel] = useState(false);
  const [groups, setGroups] = useState<OrderMessageGroup[]>([]);
  const [history, setHistory] = useState<PurchaseOrderRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [sentBanner, setSentBanner] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedRid) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setErr(null);
    setOrdersData(null);
    setInsights(null);
    setGroups([]);
    Promise.all([
      api.getOrders(selectedRid, forDate),
      api.getInsights(selectedRid, forDate),
      api.getOrderMessages(selectedRid, forDate),
      api.listPurchaseOrders(selectedRid),
    ])
      .then(([o, ins, msgs, pos]) => {
        if (cancelled) return;
        setOrdersData(o);
        setInsights(ins);
        setGroups(msgs.groups);
        setHistory(pos.purchase_orders);
      })
      .catch((e) => {
        if (!cancelled) setErr(e instanceof ApiError ? e.message : "Failed to load order list.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedRid, forDate]);

  const isOwner = user?.role === "owner";

  const formatMessage = (g: OrderMessageGroup) => {
    const restName = selectedRestaurant?.name || "Restaurant";
    const greeting = g.supplier_name !== "No supplier set" ? `Hi ${g.supplier_name}` : "Hello";
    const bullets = g.lines.map((ln) => `• ${ln.item_name} – ${formatQty(ln.order_qty, ln.unit)} ${ln.unit}`).join("\n");
    return `${greeting}, order from ${restName} for ${forDate}:\n${bullets}\nPlease confirm. – ${user?.name || "Manager"}`;
  };

  const updateLineQty = (supplierId: number | null, itemId: number, qty: number) => {
    setGroups((prev) =>
      prev.map((g) => {
        if (g.supplier_id !== supplierId) return g;
        const lines = g.lines.map((ln) =>
          ln.item_id === itemId ? { ...ln, order_qty: Math.max(0, qty) } : ln,
        );
        const updated = { ...g, lines };
        updated.message = formatMessage(updated);
        return updated;
      }),
    );
  };

  const handleSendChannel = async (g: OrderMessageGroup, channel: "whatsapp" | "sms" | "copy") => {
    if (!selectedRid) return;
    setErr(null);
    const text = formatMessage(g);
    try {
      if (channel === "copy" && navigator.clipboard) {
        await navigator.clipboard.writeText(text).catch(() => {});
      } else if (channel === "whatsapp") {
        const digits = (g.whatsapp_phone || g.phone || "").replace(/\D/g, "");
        const waUrl = digits
          ? `https://wa.me/${digits}?text=${encodeURIComponent(text)}`
          : `https://wa.me/?text=${encodeURIComponent(text)}`;
        window.open(waUrl, "_blank", "noopener");
      } else if (channel === "sms") {
        const num = (g.phone || g.whatsapp_phone || "").replace(/[^\d+]/g, "");
        window.location.href = `sms:${num}?body=${encodeURIComponent(text)}`;
      }

      const res = await api.createPurchaseOrder(selectedRid, {
        supplier_id: g.supplier_id,
        for_date: forDate,
        channel,
        lines: g.lines.map((ln) => ({
          item_id: ln.item_id,
          item_name: ln.item_name,
          unit: ln.unit,
          qty: ln.order_qty,
        })),
      });
      setHistory((prev) => [res.purchase_order, ...prev]);
      setSentBanner(`Recorded ${channel.toUpperCase()} order for ${g.supplier_name}.`);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Could not record purchase order.");
    }
  };

  return (
    <div className="space-y-3.5">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-bold text-slate-900">Suggested Order List</h1>
          <p className="text-xs text-slate-500">Safety-buffered quantities per delivery gap.</p>
        </div>
        <input
          type="date"
          value={forDate}
          onChange={(e) => setForDate(e.target.value)}
          className="rounded-xl border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
        />
      </div>

      {err && <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-3">{err}</div>}
      {sentBanner && (
        <div className="text-xs text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-xl p-2.5 flex items-center gap-1.5">
          <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
          <span>{sentBanner}</span>
        </div>
      )}

      {loading ? (
        <div className="space-y-3" aria-busy="true">
          <div className="rounded-2xl border border-slate-200 bg-white p-4 flex items-center gap-2 text-xs text-slate-600">
            <Loader2 className="w-4 h-4 animate-spin text-emerald-600 shrink-0" />
            <span>Loading order list and advice...</span>
          </div>
          {[0, 1, 2].map((k) => (
            <div key={k} className="rounded-2xl border border-slate-200 bg-white p-3.5 space-y-2 animate-pulse">
              <div className="flex justify-between">
                <div className="h-4 w-32 bg-slate-200 rounded" />
                <div className="h-4 w-16 bg-slate-200 rounded" />
              </div>
              <div className="h-3 w-3/4 bg-slate-100 rounded" />
            </div>
          ))}
        </div>
      ) : (
        <>
          {/* Gemini Advice Card */}
          {insights && (
            <div className="bg-gradient-to-br from-emerald-50 to-teal-50 border border-emerald-200 rounded-2xl p-3.5 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 text-xs font-bold text-emerald-900">
                  <Sparkles className="w-4 h-4 text-emerald-600 shrink-0" />
                  <span>{insights.label}</span>
                </div>
                <span className="text-[10px] font-semibold uppercase px-2 py-0.5 rounded-full bg-white text-emerald-700 border border-emerald-200">
                  {insights.source}
                </span>
              </div>
              <ul className="space-y-1.5 text-xs text-slate-800 list-disc pl-4">
                {insights.bullets.map((b, i) => (
                  <li key={i}>{b}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Owner-only Total Order Value */}
          {isOwner && ordersData && ordersData.total_order_value !== undefined && (
            <div className="bg-slate-900 text-white rounded-2xl p-3.5 flex items-center justify-between">
              <div className="text-xs text-slate-300">Estimated Total Order Value</div>
              <div className="text-lg font-bold">₹{ordersData.total_order_value.toLocaleString()}</div>
            </div>
          )}

          {/* Send to suppliers CTA */}
          {ordersData && (
            <button
              type="button"
              onClick={() => setShowSendPanel((v) => !v)}
              className="w-full py-2.5 rounded-xl bg-emerald-600 text-white text-xs font-semibold flex items-center justify-center gap-2 hover:bg-emerald-700"
            >
              <Send className="w-4 h-4" />
              {showSendPanel ? "Hide supplier messages" : `Send to suppliers (${groups.length})`}
            </button>
          )}

          {showSendPanel && ordersData && (
            <div className="space-y-3">
              {groups.length === 0 ? (
                <div className="rounded-2xl border border-slate-200 bg-white p-3.5 text-xs text-slate-500">
                  No positive order quantities needed for {forDate}.
                </div>
              ) : (
                groups.map((g) => (
                  <div
                    key={g.supplier_id ?? "none"}
                    className="rounded-2xl border border-emerald-200 bg-white p-3.5 space-y-2.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5">
                        <Truck className="w-4 h-4 text-emerald-600 shrink-0" />
                        <span className="text-sm font-bold text-slate-900">{g.supplier_name}</span>
                      </div>
                      {(g.whatsapp_phone || g.phone) && (
                        <span className="text-[11px] text-slate-500">{g.whatsapp_phone || g.phone}</span>
                      )}
                    </div>

                    <div className="space-y-1.5">
                      {g.lines.map((ln) => (
                        <div key={ln.item_id} className="flex items-center justify-between gap-2 text-xs">
                          <span className="text-slate-700 font-medium">{ln.item_name}</span>
                          <div className="flex items-center gap-1">
                            <input
                              type="number"
                              step="0.5"
                              min="0"
                              value={ln.order_qty}
                              onChange={(e) =>
                                updateLineQty(g.supplier_id, ln.item_id, Number(e.target.value || 0))
                              }
                              className="w-20 rounded-lg border border-slate-300 px-2 py-1 text-xs text-right"
                            />
                            <span className="text-slate-500 w-7">{ln.unit}</span>
                          </div>
                        </div>
                      ))}
                    </div>

                    <pre className="whitespace-pre-wrap rounded-xl bg-slate-50 border border-slate-200 p-2.5 text-[11px] text-slate-700 font-sans">
                      {formatMessage(g)}
                    </pre>

                    <div className="grid grid-cols-3 gap-1.5">
                      <button
                        type="button"
                        onClick={() => void handleSendChannel(g, "whatsapp")}
                        className="py-2 rounded-xl bg-emerald-600 text-white text-[11px] font-semibold flex items-center justify-center gap-1 hover:bg-emerald-700"
                      >
                        <MessageCircle className="w-3.5 h-3.5" />
                        WhatsApp
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleSendChannel(g, "sms")}
                        className="py-2 rounded-xl bg-sky-600 text-white text-[11px] font-semibold flex items-center justify-center gap-1 hover:bg-sky-700"
                      >
                        <Send className="w-3.5 h-3.5" />
                        SMS
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleSendChannel(g, "copy")}
                        className="py-2 rounded-xl border border-slate-300 bg-white text-slate-800 text-[11px] font-semibold flex items-center justify-center gap-1 hover:bg-slate-50"
                      >
                        <Copy className="w-3.5 h-3.5" />
                        Copy
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}

          {ordersData && (
            <div className="space-y-2.5">
              {ordersData.orders.length === 0 ? (
                <div className="bg-white border border-slate-200 rounded-2xl p-4 text-xs text-slate-500">
                  No order suggestions available yet for {forDate}.
                </div>
              ) : (
                ordersData.orders.map((o) => (
                  <div key={o.item_id} className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <ShoppingCart className="w-4 h-4 text-emerald-600 shrink-0" />
                        <span className="font-semibold text-sm text-slate-900">{o.item_name}</span>
                        {o.pending_approval && (
                          <span className="text-[10px] font-bold uppercase px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-800">
                            pending approval
                          </span>
                        )}
                      </div>
                      <span className="text-base font-bold text-emerald-700">
                        {formatQty(o.order_qty, o.unit)} {o.unit}
                      </span>
                    </div>
                    <div className="text-xs text-slate-600">{o.reason}</div>
                    {isOwner && o.order_value !== undefined && (
                      <div className="pt-1 border-t border-slate-100 flex items-center justify-between text-xs text-slate-700">
                        <span>Unit cost: ₹{o.cost_per_unit}</span>
                        <span className="font-semibold">Line value: ₹{o.order_value.toLocaleString()}</span>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          )}

          {history.length > 0 && (
            <div className="rounded-2xl border border-slate-200 bg-white p-3.5 space-y-2">
              <div className="text-xs font-bold text-slate-800">Purchase Order History</div>
              <div className="space-y-1.5">
                {history.slice(0, 8).map((po) => (
                  <div key={po.id} className="flex items-center justify-between text-[11px] border-t border-slate-100 pt-1.5">
                    <div>
                      <span className="font-semibold text-slate-800">{po.supplier_name}</span>
                      <span className="text-slate-500"> · {po.for_date} · {po.channel.toUpperCase()}</span>
                    </div>
                    <span className="text-slate-600">
                      {po.lines.map((l) => `${l.item_name}: ${l.qty}${l.unit}`).join(", ")}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
