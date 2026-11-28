import React, { useEffect, useState } from "react";
import { Check, Loader2 } from "lucide-react";

interface ActionButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "destructive";
  loading?: boolean;
  successTrigger?: number;
  successLabel?: string;
  shakeTrigger?: number;
  icon?: React.ReactNode;
}

export function ActionButton({
  variant = "primary",
  loading = false,
  successTrigger = 0,
  successLabel = "Saved",
  shakeTrigger = 0,
  icon,
  children,
  className = "",
  disabled,
  ...rest
}: ActionButtonProps) {
  const [showSuccess, setShowSuccess] = useState(false);
  const [shaking, setShaking] = useState(false);

  useEffect(() => {
    if (!successTrigger) return;
    setShowSuccess(true);
    const id = window.setTimeout(() => setShowSuccess(false), 1500);
    return () => window.clearTimeout(id);
  }, [successTrigger]);

  useEffect(() => {
    if (!shakeTrigger) return;
    setShaking(false);
    const raf = requestAnimationFrame(() => setShaking(true));
    const id = window.setTimeout(() => setShaking(false), 650);
    return () => {
      cancelAnimationFrame(raf);
      window.clearTimeout(id);
    };
  }, [shakeTrigger]);

  const variantCls =
    variant === "destructive"
      ? "ss-btn-destructive"
      : variant === "secondary"
      ? "ss-btn-secondary"
      : "ss-btn-primary";

  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={`ss-btn text-xs ${variantCls} ${shaking ? "ss-shake" : ""} ${className}`}
    >
      {showSuccess ? (
        <span key={successTrigger} className="inline-flex items-center gap-1.5 ss-pop">
          <Check className="w-4 h-4 shrink-0" />
          <span>{successLabel}</span>
        </span>
      ) : loading ? (
        <>
          <Loader2 className="w-4 h-4 animate-spin shrink-0" />
          <span>{children}</span>
        </>
      ) : (
        <>
          {icon}
          <span>{children}</span>
        </>
      )}
    </button>
  );
}
