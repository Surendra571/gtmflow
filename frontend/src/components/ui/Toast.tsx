import {
  createContext,
  useCallback,
  useContext,
  useState,
  type ReactNode,
} from "react";
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";

export type ToastVariant = "success" | "warning" | "error" | "info";

export interface ToastMessage {
  id: string;
  title: string;
  description?: string;
  variant?: ToastVariant;
}

interface ToastContextValue {
  pushToast: (toast: Omit<ToastMessage, "id">) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

const toastIcons: Record<ToastVariant, ReactNode> = {
  success: <CheckCircle2 className="h-5 w-5 text-[#16A34A]" />,
  warning: <AlertTriangle className="h-5 w-5 text-[#D97706]" />,
  error: <XCircle className="h-5 w-5 text-[#DC2626]" />,
  info: <Info className="h-5 w-5 text-[#2563EB]" />,
};

const toastBorders: Record<ToastVariant, string> = {
  success: "border-l-4 border-l-[#16A34A]",
  warning: "border-l-4 border-l-[#D97706]",
  error: "border-l-4 border-l-[#DC2626]",
  info: "border-l-4 border-l-[#2563EB]",
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const dismiss = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const pushToast = useCallback(
    (toast: Omit<ToastMessage, "id">) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [...prev, { ...toast, id }]);
      setTimeout(() => dismiss(id), 4500);
    },
    [dismiss]
  );

  return (
    <ToastContext.Provider value={{ pushToast }}>
      {children}
      <div
        aria-live="polite"
        className="fixed bottom-4 right-4 z-50 flex w-full max-w-sm flex-col gap-2.5 px-4 sm:px-0"
      >
        {toasts.map((t) => {
          const variant = t.variant ?? "info";
          return (
            <div
              key={t.id}
              role="status"
              className={cn(
                "flex items-start gap-3 rounded-xl border border-[#E7E5E4] bg-white p-4 shadow-elevated",
                toastBorders[variant]
              )}
            >
              <span className="mt-0.5 shrink-0">{toastIcons[variant]}</span>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-semibold text-[#1C1917]">{t.title}</p>
                {t.description && (
                  <p className="mt-0.5 text-xs text-[#78716C]">{t.description}</p>
                )}
              </div>
              <button
                type="button"
                onClick={() => dismiss(t.id)}
                aria-label="Dismiss notification"
                className="rounded p-1 text-[#78716C] hover:bg-[#FFF7ED] hover:text-[#1C1917]"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error("useToast must be used within a ToastProvider");
  }
  return ctx;
}
