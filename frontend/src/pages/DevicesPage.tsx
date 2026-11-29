import React, { useEffect, useState } from "react";
import { Copy, KeyRound, Plus, Power, RefreshCw, Scale, Wifi, WifiOff } from "lucide-react";
import { api, ApiError } from "../api/client";
import { ActionButton } from "../components/ActionButton";
import { Badge } from "../components/Badge";
import { EmptyState } from "../components/EmptyState";
import { SkeletonCards } from "../components/Skeleton";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { formatScaleTime } from "../lib/format";
import { useFirstEnter } from "../lib/motion";
import type { Device } from "../types";

export function DevicesPage() {
  const { selectedRid, selectedRestaurant, user, apiBaseUrl } = useAuth();
  const { showToast } = useToast();
  const [devices, setDevices] = useState<Device[]>([]);
  const [publicDeviceUrl, setPublicDeviceUrl] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [deviceCode, setDeviceCode] = useState("");
  const [deviceName, setDeviceName] = useState("");
  const [creating, setCreating] = useState(false);
  const [createTick, setCreateTick] = useState(0);
  const [shakeTick, setShakeTick] = useState(0);
  const [newToken, setNewToken] = useState<{ did: number; code: string; token: string; secretsH?: string } | null>(null);
  const [busyDid, setBusyDid] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const enter = useFirstEnter(!loading);

  const isOwner = user?.role === "owner";
  const isSensor = selectedRestaurant?.entry_mode === "sensor";
  const scaleTz = selectedRestaurant?.timezone || "Asia/Kolkata";

  const safeFallbackUrl = () => {
    const raw = (publicDeviceUrl || apiBaseUrl || "").trim().replace(/\/+$/, "");
    if (!raw || raw.includes("localhost") || raw.includes("127.0.0.1")) {
      return "http://192.168.1.100:5000";
    }
    return raw;
  };

  const load = async (preserveToken = false) => {
    if (!preserveToken) setNewToken(null);
    if (!selectedRid || !isSensor) {
      setDevices([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    setErr(null);
    try {
      const res = await api.listDevices(selectedRid);
      setDevices(res.devices);
      if (res.public_device_url) setPublicDeviceUrl(res.public_device_url);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Failed to load devices.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load(false);
  }, [selectedRid, isSensor]);

  if (!selectedRid) {
    return <EmptyState icon={<Scale className="w-4 h-4" />} message="Select or create a restaurant first." />;
  }

  if (!isSensor) {
    return (
      <EmptyState
        icon={<Scale className="w-4 h-4" />}
        message="This kitchen uses Manual entry mode. Switch Entry Mode to Sensor-equipped on Restaurants to connect a SmartScale."
      />
    );
  }

  const secretsSnippet = (token: string, customSnippet?: string) =>
    customSnippet ||
    `#pragma once\n#define WIFI_SSID        "your-wifi"\n#define WIFI_PASS        "your-password"\n#define SMARTSTOCK_URL   "${safeFallbackUrl()}"\n#define DEVICE_TOKEN     "${token}"`;

  const copyText = async (val: string, label: string) => {
    try {
      await navigator.clipboard.writeText(val);
      showToast(`${label} copied`, "ok");
    } catch {
      showToast("Copy failed — select and copy manually", "bad");
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!isOwner || !selectedRid) return;
    setErr(null);
    setCreating(true);
    try {
      const res = await api.createDevice(selectedRid, {
        device_code: deviceCode.trim().toUpperCase(),
        name: deviceName.trim(),
      });
      if (res.public_device_url) setPublicDeviceUrl(res.public_device_url);
      setNewToken({
        did: res.device.id,
        code: res.device.device_code,
        token: res.token,
        secretsH: res.secrets_h,
      });
      setDeviceCode("");
      setDeviceName("");
      setCreateTick((k) => k + 1);
      showToast(`Registered ${res.device.device_code}`, "ok");
      await load(true);
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to register device.");
      setShakeTick((k) => k + 1);
    } finally {
      setCreating(false);
    }
  };

  const handleRotate = async (d: Device) => {
    if (!isOwner || !selectedRid) return;
    if (!window.confirm(`Regenerate token for ${d.device_code}? The previous token will stop working immediately.`)) {
      return;
    }
    setBusyDid(d.id);
    setErr(null);
    try {
      const res = await api.rotateDeviceToken(selectedRid, d.id);
      if (res.public_device_url) setPublicDeviceUrl(res.public_device_url);
      setNewToken({
        did: res.device.id,
        code: res.device.device_code,
        token: res.token,
        secretsH: res.secrets_h,
      });
      showToast(`New token issued for ${d.device_code}`, "ok");
      await load(true);
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Token rotation failed.");
    } finally {
      setBusyDid(null);
    }
  };

  const handleToggleActive = async (d: Device) => {
    if (!isOwner || !selectedRid) return;
    setBusyDid(d.id);
    setErr(null);
    try {
      const nextActive = !d.is_active;
      const res = await api.patchDevice(selectedRid, d.id, { is_active: nextActive });
      if (!res.device.is_active && newToken?.did === d.id) {
        setNewToken(null);
      }
      showToast(`${d.device_code} ${d.is_active ? "revoked" : "reactivated"}`, "info");
      await load(true);
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to update device.");
    } finally {
      setBusyDid(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h1 className="ss-page-title">SmartScale Devices</h1>
          <p className="text-xs text-muted">
            {isOwner
              ? "Register ESP32 scales, inspect heartbeats, and manage device tokens."
              : "Live SmartScale heartbeat status (read-only for managers)."}
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load(false)}
          className="ss-btn ss-btn-secondary min-h-[36px] px-2.5 text-xs shrink-0"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Refresh
        </button>
      </div>

      {err && <div className="text-xs text-bad bg-bad-bg border border-bad/25 rounded-ctl p-3 ss-shake">{err}</div>}

      {newToken && (
        <div className="ss-card border-brand/40 bg-brand-soft/35 space-y-2.5 ss-slide-in">
          <div className="flex items-center justify-between gap-2">
            <div className="ss-card-title text-brand flex items-center gap-1.5">
              <KeyRound className="w-4 h-4 shrink-0" />
              <span>One-time Token for {newToken.code}</span>
            </div>
            <button
              type="button"
              onClick={() => setNewToken(null)}
              className="text-xs text-muted underline"
            >
              Hide
            </button>
          </div>
          <p className="text-[11px] text-text">
            Copy this token now — for security, it will not be shown again.
          </p>
          <div className="flex items-center gap-2">
            <code className="flex-1 rounded-ctl bg-card border border-line px-2.5 py-2 text-[11px] break-all text-text">
              {newToken.token}
            </code>
            <button
              type="button"
              onClick={() => void copyText(newToken.token, "Token")}
              className="ss-btn ss-btn-secondary min-h-[38px] px-2.5 text-xs shrink-0"
            >
              <Copy className="w-3.5 h-3.5" />
              Copy
            </button>
          </div>
          <div className="space-y-1">
            <div className="ss-label">include/secrets.h snippet</div>
            <pre className="whitespace-pre-wrap rounded-ctl bg-bg border border-line p-2.5 text-[11px] text-text font-mono overflow-x-auto">
              {secretsSnippet(newToken.token, newToken.secretsH)}
            </pre>
            <p className="text-[11px] text-muted">ESP32 and laptop must be on the same Wi-Fi.</p>
            <button
              type="button"
              onClick={() => void copyText(secretsSnippet(newToken.token, newToken.secretsH), "secrets.h")}
              className="ss-btn ss-btn-secondary min-h-[34px] px-2.5 text-xs"
            >
              <Copy className="w-3.5 h-3.5" />
              Copy secrets.h
            </button>
          </div>
        </div>
      )}

      {isOwner && (
        <form onSubmit={handleRegister} style={enter.cardStyle(0)} className={`ss-card space-y-2.5 ${enter.cardClass}`}>
          <div className="ss-card-title">Register Scale</div>
          <div className="grid grid-cols-2 gap-2">
            <label className="block">
              <span className="ss-label">Device code</span>
              <input
                type="text"
                required
                value={deviceCode}
                onChange={(e) => setDeviceCode(e.target.value)}
                placeholder="SCALE-01"
                className="ss-input mt-0.5 w-full text-xs"
              />
            </label>
            <label className="block">
              <span className="ss-label">Name</span>
              <input
                type="text"
                required
                value={deviceName}
                onChange={(e) => setDeviceName(e.target.value)}
                placeholder="Main Prep Scale"
                className="ss-input mt-0.5 w-full text-xs"
              />
            </label>
          </div>
          <ActionButton
            type="submit"
            loading={creating}
            successTrigger={createTick}
            successLabel="Registered"
            shakeTrigger={shakeTick}
            icon={<Plus className="w-4 h-4" />}
            className="w-full"
          >
            Register Device
          </ActionButton>
        </form>
      )}

      {loading ? (
        <SkeletonCards count={2} lines={2} />
      ) : devices.length === 0 ? (
        <EmptyState icon={<Scale className="w-4 h-4" />} message="No SmartScale devices registered yet." />
      ) : (
        <div className="space-y-2.5">
          {devices.map((d, idx) => (
            <div key={d.id} style={enter.cardStyle(idx + 1)} className={`ss-card space-y-2 ${enter.cardClass}`}>
              <div className="flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="ss-card-title truncate flex items-center gap-1.5">
                    {d.online ? (
                      <Wifi className="w-4 h-4 text-ok shrink-0" />
                    ) : (
                      <WifiOff className="w-4 h-4 text-muted shrink-0" />
                    )}
                    <span>{d.name}</span>
                  </div>
                  <div className="text-[11px] text-muted">{d.device_code}</div>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  {!d.is_active && <Badge tone="bad">revoked</Badge>}
                  <Badge tone={d.online ? "ok" : "warn"}>{d.online ? "online" : "offline"}</Badge>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-1.5 text-[11px] text-muted">
                <div>Last seen: {d.last_seen_at ? formatScaleTime(d.last_seen_at, scaleTz) : "Never"}</div>
                <div>Firmware: {d.fw_version || "—"}</div>
                <div>Wi-Fi RSSI: {d.rssi !== null ? `${d.rssi} dBm` : "—"}</div>
                <div>Queue: {d.queued_count} · IP: {d.ip || "—"}</div>
              </div>

              {isOwner && (
                <div className="pt-2 border-t border-line flex gap-2">
                  <button
                    type="button"
                    disabled={busyDid === d.id}
                    onClick={() => void handleRotate(d)}
                    className="ss-btn ss-btn-secondary min-h-[34px] px-2.5 text-xs flex-1"
                  >
                    <KeyRound className="w-3.5 h-3.5" />
                    Regenerate token
                  </button>
                  <button
                    type="button"
                    disabled={busyDid === d.id}
                    onClick={() => void handleToggleActive(d)}
                    className={`ss-btn min-h-[34px] px-2.5 text-xs ${
                      d.is_active
                        ? "bg-bad-bg border border-bad/25 text-bad"
                        : "bg-ok-bg border border-ok/25 text-ok"
                    }`}
                  >
                    <Power className="w-3.5 h-3.5" />
                    {d.is_active ? "Revoke" : "Activate"}
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
