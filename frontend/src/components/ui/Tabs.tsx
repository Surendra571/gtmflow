import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface TabItem {
  id: string;
  label: string;
  badge?: string | number;
  icon?: ReactNode;
}

export interface TabsProps {
  items: TabItem[];
  activeId: string;
  onChange: (id: string) => void;
  className?: string;
}

export function Tabs({ items, activeId, onChange, className }: TabsProps) {
  return (
    <div
      role="tablist"
      className={cn("flex items-center gap-1 border-b border-[#E7E5E4] overflow-x-auto", className)}
    >
      {items.map((item) => {
        const active = item.id === activeId;
        return (
          <button
            key={item.id}
            role="tab"
            type="button"
            aria-selected={active}
            onClick={() => onChange(item.id)}
            className={cn(
              "relative inline-flex items-center gap-2 whitespace-nowrap px-3.5 py-2.5 text-sm font-medium transition-colors",
              active ? "text-[#EA580C]" : "text-[#78716C] hover:text-[#1C1917]"
            )}
          >
            {item.icon}
            <span>{item.label}</span>
            {item.badge !== undefined && (
              <span
                className={cn(
                  "rounded-full px-2 py-0.5 text-xs font-semibold",
                  active ? "bg-[#FFEDD5] text-[#EA580C]" : "bg-[#F5F5F4] text-[#78716C]"
                )}
              >
                {item.badge}
              </span>
            )}
            {active && (
              <span className="absolute inset-x-0 bottom-0 h-0.5 rounded-t-full bg-[#F97316]" />
            )}
          </button>
        );
      })}
    </div>
  );
}
