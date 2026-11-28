import { Capacitor } from "@capacitor/core";
import { Preferences } from "@capacitor/preferences";

const DEFAULT_LAN_API = import.meta.env.VITE_API_BASE_URL || "http://192.168.1.100:5000";

export function getDefaultApiBaseUrl(): string {
  if (Capacitor.isNativePlatform()) {
    return DEFAULT_LAN_API;
  }
  if (typeof window !== "undefined") {
    const { hostname, protocol, port, origin } = window.location;
    // When served from Flask (same origin) in production/Render, use relative origin
    if (port !== "5173" && port !== "4173" && hostname !== "localhost" && hostname !== "127.0.0.1") {
      return origin;
    }
    if (port === "5000") {
      return origin;
    }
    return `${protocol}//${hostname}:5000`;
  }
  return "http://localhost:5000";
}

export async function getPref(key: string): Promise<string | null> {
  try {
    const { value } = await Preferences.get({ key });
    return value;
  } catch {
    return typeof localStorage !== "undefined" ? localStorage.getItem(key) : null;
  }
}

export async function setPref(key: string, value: string): Promise<void> {
  try {
    await Preferences.set({ key, value });
  } catch {
    // ignore native error
  }
  if (typeof localStorage !== "undefined") {
    localStorage.setItem(key, value);
  }
}

export async function removePref(key: string): Promise<void> {
  try {
    await Preferences.remove({ key });
  } catch {
    // ignore
  }
  if (typeof localStorage !== "undefined") {
    localStorage.removeItem(key);
  }
}
