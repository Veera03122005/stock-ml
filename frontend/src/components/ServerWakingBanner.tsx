import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { subscribeWakeStatus } from "../api/client";

export function ServerWakingBanner() {
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    return subscribeWakeStatus((waking, msg) => {
      setMessage(waking ? msg : null);
    });
  }, []);

  if (!message) return null;

  return (
    <div
      role="status"
      aria-live="polite"
      className="fixed top-3 left-1/2 -translate-x-1/2 z-50 w-[min(92vw,410px)] rounded-card border border-warn/40 bg-warn-bg/95 backdrop-blur px-3.5 py-2.5 shadow-card flex items-center gap-2.5 text-xs text-text"
    >
      <Loader2 className="w-4 h-4 text-warn animate-spin shrink-0" />
      <span className="font-medium leading-snug">{message}</span>
    </div>
  );
}
