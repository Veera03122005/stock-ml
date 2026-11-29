import React, { useState } from "react";
import { MapPin, Search, Store } from "lucide-react";
import { api, ApiError } from "../api/client";
import { ActionButton } from "../components/ActionButton";
import { Badge } from "../components/Badge";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { useFirstEnter } from "../lib/motion";
import type { GeocodeCandidate } from "../types";

export function RestaurantsPage() {
  const { restaurants, refreshSession, setSelectedRid, selectedRid } = useAuth();
  const { showToast } = useToast();
  const [name, setName] = useState("");
  const [cityQuery, setCityQuery] = useState("");
  const [entryMode, setEntryMode] = useState<"manual" | "sensor">("manual");
  const [updatingModeId, setUpdatingModeId] = useState<number | null>(null);
  const [candidates, setCandidates] = useState<GeocodeCandidate[]>([]);
  const [picked, setPicked] = useState<GeocodeCandidate | null>(null);
  const [searching, setSearching] = useState(false);
  const [creating, setCreating] = useState(false);
  const [createTick, setCreateTick] = useState(0);
  const [shakeTick, setShakeTick] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  const enter = useFirstEnter(true);

  const handleSearchCity = async () => {
    if (!cityQuery.trim()) return;
    setErr(null);
    setSearching(true);
    try {
      const res = await api.geocode(cityQuery.trim());
      setCandidates(res.results);
      if (res.results.length === 1) setPicked(res.results[0]);
      else setPicked(null);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "City lookup failed.");
    } finally {
      setSearching(false);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    if (candidates.length > 1 && !picked) {
      setErr("Multiple locations matched. Please select one below before creating.");
      setShakeTick((k) => k + 1);
      return;
    }
    setCreating(true);
    try {
      let chosen = picked;
      if (!chosen && cityQuery.trim()) {
        const geo = await api.geocode(cityQuery.trim());
        if (geo.results.length > 1) {
          setCandidates(geo.results);
          setPicked(null);
          setErr("Multiple locations matched. Please select one below before creating.");
          setShakeTick((k) => k + 1);
          setCreating(false);
          return;
        }
        if (geo.results.length === 1) {
          chosen = geo.results[0];
          setCandidates(geo.results);
          setPicked(chosen);
        }
      }
      const payload = chosen
        ? {
            name: name.trim(),
            city: chosen.name,
            country_code: chosen.country_code,
            lat: chosen.lat,
            lon: chosen.lon,
            timezone: chosen.timezone,
            entry_mode: entryMode,
          }
        : { name: name.trim(), city: cityQuery.trim(), entry_mode: entryMode };

      const res = await api.createRestaurant(payload);
      await refreshSession();
      setSelectedRid(res.restaurant.id);
      setName("");
      setCityQuery("");
      setEntryMode("manual");
      setCandidates([]);
      setPicked(null);
      setCreateTick((k) => k + 1);
      showToast(`Created ${res.restaurant.name}`, "ok");
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Failed to create restaurant.");
      setShakeTick((k) => k + 1);
    } finally {
      setCreating(false);
    }
  };

  const handleToggleMode = async (rid: number, nextMode: "manual" | "sensor") => {
    setUpdatingModeId(rid);
    setErr(null);
    try {
      await api.updateRestaurant(rid, { entry_mode: nextMode });
      await refreshSession();
      showToast(`Entry mode updated to ${nextMode === "sensor" ? "Sensor-equipped" : "Manual"}`, "ok");
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Failed to update entry mode.");
    } finally {
      setUpdatingModeId(null);
    }
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="ss-page-title">Restaurants</h1>
        <p className="text-xs text-muted">Add a kitchen and pick its geocoded city for weather &amp; holidays.</p>
      </div>

      <form onSubmit={handleCreate} style={enter.cardStyle(0)} className={`ss-card space-y-2.5 ${enter.cardClass}`}>
        <div className="ss-card-title">Create Restaurant</div>
        <input
          type="text"
          required
          placeholder="Restaurant name (e.g. My Biryani House)"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="ss-input w-full"
        />

        <div className="flex gap-2">
          <input
            type="text"
            required
            placeholder="City (e.g. Hyderabad)"
            value={cityQuery}
            onChange={(e) => {
              setCityQuery(e.target.value);
              setCandidates([]);
              setPicked(null);
              setErr(null);
            }}
            className="ss-input flex-1"
          />
          <ActionButton
            type="button"
            variant="secondary"
            loading={searching}
            onClick={() => void handleSearchCity()}
            icon={<Search className="w-3.5 h-3.5" />}
            className="shrink-0"
          >
            Find
          </ActionButton>
        </div>

        {candidates.length > 0 && (
          <div className="space-y-1.5 pt-1">
            <div className="ss-label">Select location:</div>
            {candidates.map((c, idx) => {
              const isSel = picked?.lat === c.lat && picked?.lon === c.lon;
              const handleToggleMode = async (rid: number, nextMode: "manual" | "sensor") => {
    setUpdatingModeId(rid);
    setErr(null);
    try {
      await api.updateRestaurant(rid, { entry_mode: nextMode });
      await refreshSession();
      showToast(`Entry mode updated to ${nextMode === "sensor" ? "Sensor-equipped" : "Manual"}`, "ok");
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Failed to update entry mode.");
    } finally {
      setUpdatingModeId(null);
    }
  };

  return (
                <button
                  key={idx}
                  type="button"
                  onClick={() => setPicked(c)}
                  className={`w-full text-left px-3 py-2 rounded-ctl border text-xs flex items-center gap-2 ${
                    isSel ? "bg-brand-soft border-brand text-brand" : "bg-bg border-line text-text"
                  }`}
                >
                  <MapPin className="w-3.5 h-3.5 shrink-0 text-brand" />
                  <span>
                    <strong>{c.name}</strong>, {c.admin1} ({c.country_code}) · {c.timezone}
                  </span>
                </button>
              );
            })}
          </div>
        )}

        {err && <div className="text-xs text-bad ss-shake">{err}</div>}

        <div>
          <div className="ss-label mb-1">Entry Mode</div>
          <div className="grid grid-cols-2 gap-2">
            {(["manual", "sensor"] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setEntryMode(m)}
                className={`min-h-[38px] rounded-ctl border text-xs font-semibold ${
                  entryMode === m
                    ? "bg-brand-soft border-brand text-brand"
                    : "bg-bg border-line text-text"
                }`}
              >
                {m === "manual" ? "Manual" : "Sensor-equipped"}
              </button>
            ))}
          </div>
        </div>

        <ActionButton
          type="submit"
          loading={creating}
          successTrigger={createTick}
          successLabel="Saved"
          shakeTrigger={shakeTick}
          className="w-full"
        >
          Create Restaurant
        </ActionButton>
      </form>

      <div className="space-y-2.5">
        {restaurants.map((r, idx) => {
          const isSensor = r.entry_mode === "sensor";
          return (
            <div
              key={r.id}
              style={enter.cardStyle(idx + 1)}
              className={`ss-card space-y-2 ${enter.cardClass} ${
                selectedRid === r.id ? "border-brand" : ""
              }`}
            >
              <button
                type="button"
                onClick={() => setSelectedRid(r.id)}
                className="w-full text-left flex items-center justify-between gap-2"
              >
                <div>
                  <div className="ss-card-title flex items-center gap-1.5">
                    <Store className="w-4 h-4 text-brand shrink-0" />
                    {r.name}
                  </div>
                  <div className="text-xs text-muted">
                    {r.city}, {r.country_code} · {r.timezone} ({r.lat.toFixed(2)}, {r.lon.toFixed(2)})
                  </div>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  {isSensor ? (
                    <Badge tone="info">Sensor</Badge>
                  ) : (
                    <span className="ss-badge border border-line bg-bg text-muted">Manual</span>
                  )}
                  {selectedRid === r.id && <Badge tone="brand">Selected</Badge>}
                </div>
              </button>
              <div className="pt-2 border-t border-line flex items-center justify-between text-xs">
                <span className="text-muted">Entry mode:</span>
                <div className="flex gap-1.5">
                  <button
                    type="button"
                    disabled={updatingModeId === r.id || !isSensor}
                    onClick={() => void handleToggleMode(r.id, "manual")}
                    className={`px-2.5 py-1 rounded-ctl border text-[11px] font-medium ${
                      !isSensor ? "bg-brand-soft border-brand text-brand" : "bg-bg border-line text-muted"
                    }`}
                  >
                    Manual
                  </button>
                  <button
                    type="button"
                    disabled={updatingModeId === r.id || isSensor}
                    onClick={() => void handleToggleMode(r.id, "sensor")}
                    className={`px-2.5 py-1 rounded-ctl border text-[11px] font-medium ${
                      isSensor ? "bg-brand-soft border-brand text-brand" : "bg-bg border-line text-muted"
                    }`}
                  >
                    Sensor-equipped
                  </button>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
