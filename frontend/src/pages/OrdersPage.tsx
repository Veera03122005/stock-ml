import React, { useEffect, useRef, useState } from "react";
import { Copy, MessageCircle, Send, ShoppingCart, Sparkles, Truck } from "lucide-react";
import { api, ApiError } from "../api/client";
import { ActionButton } from "../components/ActionButton";
import { Badge } from "../components/Badge";
import { CountUp } from "../components/CountUp";
import { EmptyState } from "../components/EmptyState";
import { SkeletonCards } from "../components/Skeleton";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { formatQty } from "../lib/format";
import { useFirstEnter } from "../lib/motion";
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
  const { showToast } = useToast();
  const [forDate, setForDate] = useState(tomorrowIso);
  const [ordersData, setOrdersData] = useState<OrdersResponse | null>(null);
  const [insights, setInsights] = useState<InsightsResponse | null>(null);
  const [showSendPanel, setShowSendPanel] = useState(false);
  const [groups, setGroups] = useState<OrderMessageGroup[]>([]);
  const [history, setHistory] = useState<PurchaseOrderRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [insightsLoading, setInsightsLoading] = useState(true);
  const [sendingKey, setSendingKey] = useState<string | null>(null);
  const [sentTicks, setSentTicks] = useState<Record<string, number>>({});
  const [err, setErr] = useState<string | null>(null);
  const pendingIdemKeysRef = useRef<Record<string, string>>({});

  const enter = useFirstEnter(Boolean(ordersData && !loading));

  useEffect(() => {
    if (!selectedRid) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setErr(null);
    setOrdersData(null);
    setGroups([]);
    Promise.all([
      api.getOrders(selectedRid, forDate),
      api.getOrderMessages(selectedRid, forDate),
      api.listPurchaseOrders(selectedRid),
    ])
      .then(([o, msgs, pos]) => {
        if (cancelled) return;
        setOrdersData(o);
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

  useEffect(() => {
    if (!selectedRid) {
      setInsightsLoading(false);
      return;
    }
    let cancelled = false;
    setInsightsLoading(true);
    setInsights(null);
    api
      .getInsights(selectedRid, forDate)
      .then((ins) => {
        if (!cancelled) setInsights(ins);
      })
      .catch(() => {
        if (!cancelled) setInsights(null);
      })
      .finally(() => {
        if (!cancelled) setInsightsLoading(false);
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

  const channelLabel = (channel: string) =>
    channel === "whatsapp" ? "WhatsApp" : channel === "sms" ? "SMS" : "Copy";

  const formatSentBadge = (po: PurchaseOrderRecord) => {
    const dt = po.sent_at ? new Date(po.sent_at) : null;
    const hhmm =
      dt && !Number.isNaN(dt.getTime())
        ? dt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false })
        : "";
    return `Sent${hhmm ? ` at ${hhmm}` : ""} via ${channelLabel(po.channel)}`;
  };

  const latestPoForGroup = (supplierId: number | null) =>
    history.find((po) => po.for_date === forDate && (po.supplier_id ?? null) === (supplierId ?? null)) || null;

  const handleSendChannel = async (g: OrderMessageGroup, channel: "whatsapp" | "sms" | "copy") => {
    if (!selectedRid || sendingKey !== null) return;
    const key = `${g.supplier_id ?? "none"}:${channel}`;
    const existingPo = latestPoForGroup(g.supplier_id);
    if (existingPo) {
      const confirmed = window.confirm(
        `${formatSentBadge(existingPo)} for ${g.supplier_name} on ${forDate}. Send another order?`,
      );
      if (!confirmed) return;
    }

    setErr(null);
    setSendingKey(key);
    const attemptMapKey = `${selectedRid}:${forDate}:${key}`;
    if (!pendingIdemKeysRef.current[attemptMapKey]) {
      pendingIdemKeysRef.current[attemptMapKey] =
        typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
          ? crypto.randomUUID()
          : `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
    }
    const idempotencyKey = pendingIdemKeysRef.current[attemptMapKey];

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
        idempotency_key: idempotencyKey,
        lines: g.lines.map((ln) => ({
          item_id: ln.item_id,
          item_name: ln.item_name,
          unit: ln.unit,
          qty: ln.order_qty,
        })),
      });
      delete pendingIdemKeysRef.current[attemptMapKey];
      setHistory((prev) =>
        prev.some((x) => x.id === res.purchase_order.id) ? prev : [res.purchase_order, ...prev],
      );
      const okMsg = `Recorded ${channelLabel(channel)} order for ${g.supplier_name}.`;
      setSentTicks((prev) => ({ ...prev, [key]: (prev[key] || 0) + 1 }));
      showToast(okMsg, "ok");
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Could not record purchase order.");
    } finally {
      setSendingKey(null);
    }
  };

  return (
    <div className="space-y-3.5">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h1 className="ss-page-title">Suggested Order List</h1>
          <p className="text-xs text-muted">Safety-buffered quantities per delivery gap.</p>
        </div>
        <input
          type="date"
          value={forDate}
          onChange={(e) => {
            setErr(null);
            setForDate(e.target.value);
          }}
          className="ss-input min-h-[38px] px-2.5 py-1 text-xs"
        />
      </div>

      {err && <div className="text-xs text-bad bg-bad-bg border border-bad/25 rounded-ctl p-3 ss-shake">{err}</div>}

      {insightsLoading ? (
        <div className="ss-card space-y-2">
          <div className="flex items-center gap-1.5 ss-card-title text-brand">
            <Sparkles className="w-4 h-4 shrink-0" />
            <span className="text-xs">SmartStock advice</span>
          </div>
          <SkeletonCards count={1} lines={3} />
        </div>
      ) : (
        insights && (
          <div
            style={enter.cardStyle(0)}
            className={`ss-card bg-brand-soft/45 border-brand/30 space-y-2 ${enter.cardClass}`}
          >
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 ss-card-title text-brand">
                <Sparkles className="w-4 h-4 shrink-0" />
                <span className="text-xs">
                  {insights.source === "template" ? "SmartStock advice" : insights.label}
                </span>
              </div>
              <Badge tone={insights.source === "gemini" ? "brand" : "info"}>{insights.source}</Badge>
            </div>
            <ul className="space-y-1.5 text-xs text-text list-disc pl-4">
              {insights.bullets.map((b, i) => (
                <li key={i}>{b}</li>
              ))}
            </ul>
          </div>
        )
      )}

      {loading ? (
        <SkeletonCards count={4} lines={2} />
      ) : (
        <>

          {isOwner && ordersData && ordersData.total_order_value !== undefined && (
            <div
              style={enter.cardStyle(1)}
              className={`ss-card bg-brand text-on-brand border-brand flex items-center justify-between ${enter.cardClass}`}
            >
              <div className="text-xs opacity-90 font-medium">Estimated Total Order Value</div>
              <div className="text-[22px] font-semibold tabular-nums">
                ₹<CountUp value={ordersData.total_order_value} format={(v) => Math.round(v).toLocaleString("en-IN")} />
              </div>
            </div>
          )}

          {ordersData && (
            <button
              type="button"
              onClick={() => setShowSendPanel((v) => !v)}
              className="ss-btn ss-btn-primary w-full text-xs"
            >
              <Send className="w-4 h-4" />
              {showSendPanel ? "Hide supplier messages" : `Send to suppliers (${groups.length})`}
            </button>
          )}

          {showSendPanel && ordersData && (
            <div className="space-y-3">
              {groups.length === 0 ? (
                <EmptyState
                  icon={<Truck className="w-4 h-4" />}
                  message={`No positive order quantities needed for ${forDate}.`}
                />
              ) : (
                groups.map((g) => {
                  const existingPo = latestPoForGroup(g.supplier_id);
                  return (
                    <div
                      key={g.supplier_id ?? "none"}
                      className="ss-card border-brand/35 space-y-2.5 ss-slide-in"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5">
                          <Truck className="w-4 h-4 text-brand shrink-0" />
                          <span className="ss-card-title">{g.supplier_name}</span>
                        </div>
                        {(g.whatsapp_phone || g.phone) && (
                          <span className="text-[11px] text-muted">{g.whatsapp_phone || g.phone}</span>
                        )}
                      </div>

                      {existingPo && (
                        <div>
                          <Badge tone="ok">{formatSentBadge(existingPo)}</Badge>
                        </div>
                      )}

                    <div className="space-y-1.5">
                      {g.lines.map((ln) => (
                        <div key={ln.item_id} className="flex items-center justify-between gap-2 text-xs">
                          <span className="text-text font-medium">{ln.item_name}</span>
                          <div className="flex items-center gap-1.5">
                            <input
                              type="number"
                              inputMode="decimal"
                              step="0.5"
                              min="0"
                              value={ln.order_qty}
                              onChange={(e) =>
                                updateLineQty(g.supplier_id, ln.item_id, Number(e.target.value || 0))
                              }
                              className="ss-input min-h-[36px] w-20 px-2 py-1 text-xs text-right"
                            />
                            <span className="ss-unit w-7">{ln.unit}</span>
                          </div>
                        </div>
                      ))}
                    </div>

                    <pre className="whitespace-pre-wrap rounded-ctl bg-bg border border-line p-2.5 text-[11px] text-text font-sans">
                      {formatMessage(g)}
                    </pre>

                    <div className="grid grid-cols-3 gap-1.5">
                      <ActionButton
                        type="button"
                        disabled={sendingKey !== null}
                        loading={sendingKey === `${g.supplier_id ?? "none"}:whatsapp`}
                        successTrigger={sentTicks[`${g.supplier_id ?? "none"}:whatsapp`] || 0}
                        successLabel="Sent"
                        icon={<MessageCircle className="w-3.5 h-3.5" />}
                        onClick={() => void handleSendChannel(g, "whatsapp")}
                        className="text-[11px] px-2"
                      >
                        WhatsApp
                      </ActionButton>
                      <ActionButton
                        type="button"
                        variant="secondary"
                        disabled={sendingKey !== null}
                        loading={sendingKey === `${g.supplier_id ?? "none"}:sms`}
                        successTrigger={sentTicks[`${g.supplier_id ?? "none"}:sms`] || 0}
                        successLabel="Sent"
                        icon={<Send className="w-3.5 h-3.5 text-info" />}
                        onClick={() => void handleSendChannel(g, "sms")}
                        className="bg-info-bg border-info/25 text-info text-[11px] px-2"
                      >
                        SMS
                      </ActionButton>
                      <ActionButton
                        type="button"
                        variant="secondary"
                        disabled={sendingKey !== null}
                        loading={sendingKey === `${g.supplier_id ?? "none"}:copy`}
                        successTrigger={sentTicks[`${g.supplier_id ?? "none"}:copy`] || 0}
                        successLabel="Copied"
                        icon={<Copy className="w-3.5 h-3.5" />}
                        onClick={() => void handleSendChannel(g, "copy")}
                        className="text-[11px] px-2"
                      >
                        Copy
                      </ActionButton>
                    </div>
                  </div>
                  );
                })
              )}
            </div>
          )}

          {ordersData && (
            <div className="space-y-2.5">
              {ordersData.orders.length === 0 ? (
                <EmptyState
                  icon={<ShoppingCart className="w-4 h-4" />}
                  message={`No order suggestions available yet for ${forDate}.`}
                />
              ) : (
                ordersData.orders.map((o, idx) => (
                  <div
                    key={o.item_id}
                    style={enter.cardStyle(idx + 2)}
                    className={`ss-card space-y-1.5 ${enter.cardClass}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <ShoppingCart className="w-4 h-4 text-brand shrink-0" />
                        <span className="ss-card-title truncate">{o.item_name}</span>
                        {o.pending_approval && <Badge tone="warn">pending approval</Badge>}
                      </div>
                      <span className="ss-key-number text-brand shrink-0">
                        <CountUp value={o.order_qty} format={(v) => formatQty(v, o.unit)} />{" "}
                        <span className="ss-unit">{o.unit}</span>
                      </span>
                    </div>
                    <div className="text-xs text-muted">{o.reason}</div>
                    {isOwner && o.order_value !== undefined && (
                      <div className="pt-1.5 border-t border-line flex items-center justify-between text-xs text-muted">
                        <span>Unit cost: ₹{o.cost_per_unit}</span>
                        <span className="font-semibold text-text">
                          Line value: ₹{o.order_value.toLocaleString("en-IN")}
                        </span>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          )}

          {history.length > 0 && (
            <div className="ss-card space-y-2">
              <div className="ss-card-title">Purchase Order History</div>
              <div className="space-y-1.5">
                {history.slice(0, 8).map((po) => (
                  <div key={po.id} className="flex items-center justify-between gap-2 text-[11px] border-t border-line pt-1.5">
                    <div>
                      <span className="font-semibold text-text">{po.supplier_name}</span>
                      <span className="text-muted"> · {po.for_date} · {po.channel.toUpperCase()}</span>
                    </div>
                    <span className="text-muted text-right">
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
