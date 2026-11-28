import { useEffect, useRef, useState } from "react";
import type React from "react";

/**
 * Triggers fadeUp card stagger on first load of a screen only (not on refetches or re-renders).
 */
export function useFirstEnter(hasData: boolean) {
  const animatedOnceRef = useRef(false);
  const [phase, setPhase] = useState<"waiting" | "entering" | "settled">("waiting");

  useEffect(() => {
    if (!hasData || animatedOnceRef.current) return;
    animatedOnceRef.current = true;
    setPhase("entering");
    const timer = window.setTimeout(() => setPhase("settled"), 1100);
    return () => window.clearTimeout(timer);
  }, [hasData]);

  return {
    cardClass: phase === "entering" ? "ss-enter" : "",
    cardStyle: (index: number): React.CSSProperties | undefined =>
      phase === "entering" ? { animationDelay: `${Math.min(index, 7) * 70}ms` } : undefined,
  };
}
