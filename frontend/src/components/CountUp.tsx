import React, { useEffect, useRef, useState } from "react";

interface CountUpProps {
  value: number;
  format?: (val: number) => string;
  durationMs?: number;
  className?: string;
}

function prefersReducedMotion(): boolean {
  try {
    return Boolean(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  } catch {
    return false;
  }
}

export function CountUp({ value, format, durationMs = 700, className }: CountUpProps) {
  const firstDoneRef = useRef(false);
  const [display, setDisplay] = useState<number>(() => {
    if (typeof window !== "undefined" && prefersReducedMotion()) {
      firstDoneRef.current = true;
      return value;
    }
    return 0;
  });

  useEffect(() => {
    if (!Number.isFinite(value)) {
      setDisplay(0);
      return;
    }
    if (firstDoneRef.current || prefersReducedMotion()) {
      firstDoneRef.current = true;
      setDisplay(value);
      return;
    }

    let raf = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const elapsed = now - start;
      const t = Math.min(1, elapsed / durationMs);
      const eased = 1 - Math.pow(1 - t, 3);
      setDisplay(value * eased);
      if (t < 1) {
        raf = requestAnimationFrame(tick);
      } else {
        firstDoneRef.current = true;
        setDisplay(value);
      }
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value, durationMs]);

  const text = format ? format(display) : String(Math.round(display));
  return <span className={className}>{text}</span>;
}
