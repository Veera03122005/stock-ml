import React, { createContext, useCallback, useContext, useState } from "react";
import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";

export type ToastVariant = "ok" | "bad" | "warn" | "info";

interface ToastItem {
  id: number;
  message: string;
  variant: ToastVariant;
}

interface ToastContextValue {
  showToast: (message: string, variant?: ToastVariant) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

let nextToastId = 1;

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback((message: string, variant: ToastVariant = "ok") => {
    const id = nextToastId++;
    setToasts((prev) => [...prev.slice(-2), { id, message, variant }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3500);
  }, []);

  const variantClasses = (v: ToastVariant) => {
    if (v === "ok") return "bg-ok-bg text-ok border-ok/30";
    if (v === "bad") return "bg-bad-bg text-bad border-bad/30";
    if (v === "warn") return "bg-warn-bg text-warn border-warn/30";
    return "bg-info-bg text-info border-info/30";
  };

  const variantIcon = (v: ToastVariant) => {
    if (v === "ok") return <CheckCircle2 className="w-4 h-4 shrink-0" />;
    if (v === "bad" || v === "warn") return <AlertTriangle className="w-4 h-4 shrink-0" />;
    return <Info className="w-4 h-4 shrink-0" />;
  };

  return (
    <ToastContext.Provider value={{ showToast }}>
      {children}
      {toasts.length > 0 && (
        <div
          aria-live="polite"
          className="fixed bottom-20 left-1/2 -translate-x-1/2 z-50 w-full max-w-[402px] px-3 space-y-2 pointer-events-none print:hidden"
        >
          {toasts.map((t) => (
            <div
              key={t.id}
              className={`ss-slide-in pointer-events-auto rounded-card border shadow-card px-3.5 py-2.5 text-xs font-semibold flex items-center justify-between gap-2 ${variantClasses(t.variant)}`}
            >
              <div className="flex items-center gap-2 min-w-0">
                {variantIcon(t.variant)}
                <span className="truncate">{t.message}</span>
              </div>
              <button
                type="button"
                aria-label="Dismiss notification"
                onClick={() => dismiss(t.id)}
                className="p-1 rounded-ctl opacity-80 hover:opacity-100"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used inside ToastProvider");
  return ctx;
}
