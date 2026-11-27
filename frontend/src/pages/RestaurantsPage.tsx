import React, { useState } from "react";
import { MapPin, Search, Store } from "lucide-react";
import { api, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { GeocodeCandidate } from "../types";

export function RestaurantsPage() {
  const { restaurants, refreshSession, setSelectedRid, selectedRid } = useAuth();
  const [name, setName] = useState("");
  const [cityQuery, setCityQuery] = useState("");
  const [candidates, setCandidates] = useState<GeocodeCandidate[]>([]);
  const [picked, setPicked] = useState<GeocodeCandidate | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const handleSearchCity = async () => {
    if (!cityQuery.trim()) return;
    setErr(null);
    try {
      const res = await api.geocode(cityQuery.trim());
      setCandidates(res.results);
      if (res.results.length === 1) setPicked(res.results[0]);
      else setPicked(null);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "City lookup failed.");
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    try {
      const payload = picked
        ? {
            name: name.trim(),
            city: picked.name,
            country_code: picked.country_code,
            lat: picked.lat,
            lon: picked.lon,
            timezone: picked.timezone,
          }
        : { name: name.trim(), city: cityQuery.trim() };

      const res = await api.createRestaurant(payload);
      await refreshSession();
      setSelectedRid(res.restaurant.id);
      setName("");
      setCityQuery("");
      setCandidates([]);
      setPicked(null);
      setMsg(`Created ${res.restaurant.name}.`);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Failed to create restaurant.");
    }
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-bold text-slate-900">Restaurants</h1>
        <p className="text-xs text-slate-500">Add a kitchen and pick its geocoded city for weather &amp; holidays.</p>
      </div>

      <form onSubmit={handleCreate} className="bg-white border border-slate-200 rounded-2xl p-3.5 space-y-2.5">
        <div className="text-xs font-bold text-slate-800">Create Restaurant</div>
        <input
          type="text"
          required
          placeholder="Restaurant name (e.g. My Biryani House)"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
        />

        <div className="flex gap-2">
          <input
            type="text"
            required
            placeholder="City (e.g. Hyderabad)"
            value={cityQuery}
            onChange={(e) => setCityQuery(e.target.value)}
            className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-sm"
          />
          <button
            type="button"
            onClick={() => void handleSearchCity()}
            className="px-3 py-2 rounded-xl bg-slate-900 text-white text-xs font-semibold flex items-center gap-1"
          >
            <Search className="w-3.5 h-3.5" /> Find
          </button>
        </div>

        {candidates.length > 0 && (
          <div className="space-y-1.5 pt-1">
            <div className="text-[11px] font-semibold text-slate-600">Select location:</div>
            {candidates.map((c, idx) => {
              const isSel = picked?.lat === c.lat && picked?.lon === c.lon;
              return (
                <button
                  key={idx}
                  type="button"
                  onClick={() => setPicked(c)}
                  className={`w-full text-left px-3 py-2 rounded-xl border text-xs flex items-center gap-2 ${
                    isSel ? "bg-emerald-50 border-emerald-400 text-emerald-900" : "bg-slate-50 border-slate-200"
                  }`}
                >
                  <MapPin className="w-3.5 h-3.5 shrink-0 text-emerald-600" />
                  <span>
                    <strong>{c.name}</strong>, {c.admin1} ({c.country_code}) · {c.timezone}
                  </span>
                </button>
              );
            })}
          </div>
        )}

        {msg && <div className="text-xs text-emerald-700">{msg}</div>}
        {err && <div className="text-xs text-rose-700">{err}</div>}

        <button
          type="submit"
          className="w-full py-2.5 rounded-xl bg-emerald-600 text-white text-xs font-semibold"
        >
          Create Restaurant
        </button>
      </form>

      <div className="space-y-2">
        {restaurants.map((r) => (
          <button
            key={r.id}
            type="button"
            onClick={() => setSelectedRid(r.id)}
            className={`w-full text-left bg-white border rounded-2xl p-3 flex items-center justify-between ${
              selectedRid === r.id ? "border-emerald-500 ring-1 ring-emerald-500" : "border-slate-200"
            }`}
          >
            <div>
              <div className="font-semibold text-sm text-slate-900 flex items-center gap-1.5">
                <Store className="w-4 h-4 text-emerald-600" />
                {r.name}
              </div>
              <div className="text-xs text-slate-500">
                {r.city}, {r.country_code} · {r.timezone} ({r.lat.toFixed(2)}, {r.lon.toFixed(2)})
              </div>
            </div>
            {selectedRid === r.id && (
              <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">
                Selected
              </span>
            )}
          </button>
        ))}
      </div>
    </div>
  );
}
