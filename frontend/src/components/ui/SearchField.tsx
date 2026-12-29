import { Search, X } from "lucide-react";
import { Input, type InputProps } from "./Input";
import { cn } from "@/lib/utils";

export interface SearchFieldProps extends Omit<InputProps, "leftElement" | "rightElement"> {
  value: string;
  onValueChange: (value: string) => void;
  shortcutHint?: string;
}

export function SearchField({
  value,
  onValueChange,
  shortcutHint,
  placeholder = "Search...",
  className,
  ...props
}: SearchFieldProps) {
  return (
    <Input
      type="search"
      value={value}
      onChange={(e) => onValueChange(e.target.value)}
      placeholder={placeholder}
      className={cn("pr-14", className)}
      leftElement={<Search className="h-4 w-4" aria-hidden="true" />}
      rightElement={
        value ? (
          <button
            type="button"
            onClick={() => onValueChange("")}
            aria-label="Clear search"
            className="rounded p-0.5 text-[#78716C] hover:bg-[#FFEDD5] hover:text-[#1C1917]"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        ) : shortcutHint ? (
          <kbd className="hidden rounded border border-[#E7E5E4] bg-[#FFF7ED] px-1.5 py-0.5 text-[10px] font-medium text-[#78716C] sm:inline-block">
            {shortcutHint}
          </kbd>
        ) : null
      }
      {...props}
    />
  );
}
