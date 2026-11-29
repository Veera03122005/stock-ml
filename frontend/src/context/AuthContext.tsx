import React, { createContext, useContext, useEffect, useState } from "react";
import { api, ApiError, getApiBaseUrl, initApiConfig, isMockMode, setApiBaseUrl, setMockMode, setToken } from "../api/client";
import { getPref, removePref, setPref } from "../lib/storage";
import type { Restaurant, Role, User } from "../types";

const KEY_SELECTED_RID = "smartstock_selected_rid";

interface AuthContextValue {
  ready: boolean;
  user: User | null;
  restaurants: Restaurant[];
  selectedRid: number | null;
  selectedRestaurant: Restaurant | null;
  apiBaseUrl: string;
  mockMode: boolean;
  setSelectedRid: (rid: number) => void;
  updateApiBaseUrl: (url: string) => Promise<void>;
  toggleMockMode: (enabled: boolean) => Promise<void>;
  login: (email: string, password: string) => Promise<User>;
  register: (name: string, email: string, password: string) => Promise<User>;
  refreshSession: () => Promise<void>;
  logout: () => Promise<void>;
  hasRole: (...roles: Role[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false);
  const [user, setUser] = useState<User | null>(null);
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [selectedRid, setSelectedRidState] = useState<number | null>(null);
  const [apiBaseUrl, setApiBaseUrlState] = useState<string>(getApiBaseUrl());
  const [mockMode, setMockModeState] = useState<boolean>(isMockMode());

  const applyRestaurants = async (list: Restaurant[]) => {
    setRestaurants(list);
    if (list.length === 0) {
      setSelectedRidState(null);
      return;
    }
    const saved = await getPref(KEY_SELECTED_RID);
    const savedId = saved ? Number(saved) : null;
    if (savedId && list.some((r) => r.id === savedId)) {
      setSelectedRidState(savedId);
    } else {
      setSelectedRidState(list[0].id);
      await setPref(KEY_SELECTED_RID, String(list[0].id));
    }
  };

  useEffect(() => {
    (async () => {
      try {
        const cfg = await Promise.race([
          initApiConfig(),
          new Promise<{ baseUrl: string; token: string | null; useMocks: boolean }>((resolve) =>
            setTimeout(
              () => resolve({ baseUrl: getApiBaseUrl(), token: null, useMocks: false }),
              2500,
            ),
          ),
        ]);
        setApiBaseUrlState(cfg.baseUrl);
        setMockModeState(cfg.useMocks);
        if (cfg.token) {
          try {
            const me = await api.getMe(15000);
            setUser(me.user);
            await applyRestaurants(me.restaurants);
          } catch (err) {
            if (err instanceof ApiError && err.status === 401) {
              await setToken(null);
            }
            setUser(null);
            setRestaurants([]);
          }
        }
      } finally {
        setReady(true);
      }
    })();
  }, []);

  const setSelectedRid = (rid: number) => {
    setSelectedRidState(rid);
    void setPref(KEY_SELECTED_RID, String(rid));
  };

  const updateApiBaseUrl = async (url: string) => {
    await setApiBaseUrl(url);
    setApiBaseUrlState(getApiBaseUrl());
  };

  const toggleMockMode = async (enabled: boolean) => {
    await setMockMode(enabled);
    setMockModeState(enabled);
  };

  const login = async (email: string, password: string) => {
    const res = await api.login(email, password);
    await setToken(res.token);
    setUser(res.user);
    await applyRestaurants(res.restaurants);
    return res.user;
  };

  const register = async (name: string, email: string, password: string) => {
    const res = await api.register(name, email, password);
    await setToken(res.token);
    setUser(res.user);
    await applyRestaurants(res.restaurants);
    return res.user;
  };

  const refreshSession = async () => {
    const me = await api.getMe();
    setUser(me.user);
    await applyRestaurants(me.restaurants);
  };

  const logout = async () => {
    await setToken(null);
    await removePref(KEY_SELECTED_RID);
    setUser(null);
    setRestaurants([]);
    setSelectedRidState(null);
  };

  const selectedRestaurant = restaurants.find((r) => r.id === selectedRid) || null;
  const hasRole = (...roles: Role[]) => Boolean(user && roles.includes(user.role));

  return (
    <AuthContext.Provider
      value={{
        ready,
        user,
        restaurants,
        selectedRid,
        selectedRestaurant,
        apiBaseUrl,
        mockMode,
        setSelectedRid,
        updateApiBaseUrl,
        toggleMockMode,
        login,
        register,
        refreshSession,
        logout,
        hasRole,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
