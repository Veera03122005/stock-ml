import React from "react";

export type BadgeTone = "brand" | "ok" | "warn" | "bad" | "info";

const TONE_MAP: Record<BadgeTone, string> = {
  brand: "bg-brand-soft text-brand",
  ok: "bg-ok-bg text-ok",
  warn: "bg-warn-bg text-warn",
  bad: "bg-bad-bg text-bad",
  info: "bg-info-bg text-info",
};

export function Badge({
  tone = "brand",
  children,
  className = "",
}: {
  tone?: BadgeTone;
  children: React.ReactNode;
  className?: string;
}) {
  return <span className={`ss-badge ${TONE_MAP[tone]} ${className}`}>{children}</span>;
}
