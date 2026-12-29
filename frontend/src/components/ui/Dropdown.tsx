import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Check, ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

export interface DropdownOption {
  value: string;
  label: string;
  description?: string;
  icon?: ReactNode;
}

export interface DropdownProps {
  label?: string;
  options: DropdownOption[];
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  className?: string;
  align?: "left" | "right";
}

export function Dropdown({
  label,
  options,
  value,
  onChange,
  placeholder = "Select option",
  className,
  align = "left",
}: DropdownProps) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const buttonId = useId();
  const selected = options.find((opt) => opt.value === value);

  useEffect(() => {
    function handleOutside(event: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    function handleEscape(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleEscape);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleEscape);
    };
  }, []);

  return (
    <div ref={containerRef} className={cn("relative inline-block w-full", className)}>
      {label && (
        <label htmlFor={buttonId} className="mb-1.5 block text-sm font-medium text-[#1C1917]">
          {label}
        </label>
      )}
      <button
        id={buttonId}
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="flex h-9 w-full items-center justify-between gap-2 rounded-lg border border-[#E7E5E4] bg-white px-3 text-sm text-[#1C1917] transition-colors hover:border-[#D6D3D1] focus:border-[#F97316] focus:outline-none focus:ring-2 focus:ring-[#F97316]/20"
      >
        <span className="flex items-center gap-2 truncate">
          {selected?.icon}
          <span className={cn("truncate", !selected && "text-[#78716C]")}>
            {selected ? selected.label : placeholder}
          </span>
        </span>
        <ChevronDown
          className={cn("h-4 w-4 shrink-0 text-[#78716C] transition-transform", open && "rotate-180")}
        />
      </button>

      {open && (
        <ul
          role="listbox"
          aria-labelledby={buttonId}
          className={cn(
            "absolute z-40 mt-1.5 min-w-full w-60 rounded-xl border border-[#E7E5E4] bg-white p-1 shadow-elevated",
            align === "right" ? "right-0" : "left-0"
          )}
        >
          {options.map((opt) => {
            const isSelected = opt.value === value;
            return (
              <li key={opt.value} role="option" aria-selected={isSelected}>
                <button
                  type="button"
                  onClick={() => {
                    onChange(opt.value);
                    setOpen(false);
                  }}
                  className={cn(
                    "flex w-full items-start justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-sm transition-colors",
                    isSelected
                      ? "bg-[#FFF7ED] text-[#1C1917] font-medium"
                      : "text-[#1C1917] hover:bg-[#FAFAF9]"
                  )}
                >
                  <span className="flex items-start gap-2">
                    {opt.icon && <span className="mt-0.5 shrink-0">{opt.icon}</span>}
                    <span>
                      <span className="block">{opt.label}</span>
                      {opt.description && (
                        <span className="block text-xs font-normal text-[#78716C]">
                          {opt.description}
                        </span>
                      )}
                    </span>
                  </span>
                  {isSelected && <Check className="mt-0.5 h-4 w-4 shrink-0 text-[#F97316]" />}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
