export function formatQty(value: number | null | undefined, unit?: string): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "0";
  }
  if (unit === "pcs") {
    return String(Math.round(value));
  }
  const rounded = Number(value.toFixed(1));
  return String(rounded);
}

export function formatScaleTime(isoStr: string | null | undefined, tz = "Asia/Kolkata"): string {
  if (!isoStr) return "";
  const dt = new Date(isoStr);
  if (Number.isNaN(dt.getTime())) return "";
  try {
    return dt.toLocaleTimeString("en-IN", {
      timeZone: tz || "Asia/Kolkata",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    });
  } catch {
    return dt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
  }
}
