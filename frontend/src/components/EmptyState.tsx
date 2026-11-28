import React from "react";

export function EmptyState({
  icon,
  message,
  tone = "neutral",
}: {
  icon: React.ReactNode;
  message: string;
  tone?: "neutral" | "ok";
}) {
  return (
    <div
      className={`ss-card flex items-center gap-2.5 text-xs ${
        tone === "ok" ? "bg-ok-bg text-ok border-ok/20" : "text-muted"
      }`}
    >
      <span className="shrink-0">{icon}</span>
      <span>{message}</span>
    </div>
  );
}
