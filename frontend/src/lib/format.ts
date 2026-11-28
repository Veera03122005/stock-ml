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
