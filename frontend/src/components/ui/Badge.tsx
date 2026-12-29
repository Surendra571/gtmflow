import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export type BadgeVariant = "brand" | "success" | "warning" | "error" | "info" | "neutral";

export interface StatusBadgeProps {
  variant?: BadgeVariant;
  dot?: boolean;
  children: ReactNode;
  className?: string;
}

const badgeStyles: Record<BadgeVariant, { pill: string; dot: string }> = {
  brand: {
    pill: "bg-[#FFEDD5] text-[#EA580C] border-[#FDBA74]/60",
    dot: "bg-[#F97316]",
  },
  success: {
    pill: "bg-[#DCFCE7] text-[#16A34A] border-[#86EFAC]/60",
    dot: "bg-[#16A34A]",
  },
  warning: {
    pill: "bg-[#FEF3C7] text-[#D97706] border-[#FCD34D]/60",
    dot: "bg-[#D97706]",
  },
  error: {
    pill: "bg-[#FEE2E2] text-[#DC2626] border-[#FCA5A5]/60",
    dot: "bg-[#DC2626]",
  },
  info: {
    pill: "bg-[#DBEAFE] text-[#2563EB] border-[#93C5FD]/60",
    dot: "bg-[#2563EB]",
  },
  neutral: {
    pill: "bg-[#F5F5F4] text-[#78716C] border-[#E7E5E4]",
    dot: "bg-[#78716C]",
  },
};

export function StatusBadge({
  variant = "neutral",
  dot = true,
  children,
  className,
}: StatusBadgeProps) {
  const style = badgeStyles[variant];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium",
        style.pill,
        className
      )}
    >
      {dot && <span className={cn("h-1.5 w-1.5 rounded-full", style.dot)} aria-hidden="true" />}
      {children}
    </span>
  );
}
