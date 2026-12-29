import { forwardRef, useId, type InputHTMLAttributes, type ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  hint?: string;
  error?: string;
  leftElement?: ReactNode;
  rightElement?: ReactNode;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ className, label, hint, error, leftElement, rightElement, id, ...props }, ref) => {
    const generatedId = useId();
    const inputId = id ?? generatedId;

    return (
      <div className="w-full space-y-1.5">
        {label && (
          <label htmlFor={inputId} className="block text-sm font-medium text-[#1C1917]">
            {label}
          </label>
        )}
        <div className="relative flex items-center">
          {leftElement && (
            <span className="pointer-events-none absolute left-3 text-[#78716C]">{leftElement}</span>
          )}
          <input
            ref={ref}
            id={inputId}
            aria-invalid={Boolean(error)}
            className={cn(
              "h-9 w-full rounded-lg border bg-white px-3 text-sm text-[#1C1917] placeholder:text-[#78716C]/70 transition-colors",
              "focus:border-[#F97316] focus:outline-none focus:ring-2 focus:ring-[#F97316]/20",
              "disabled:cursor-not-allowed disabled:bg-[#FAFAF9] disabled:text-[#78716C]",
              error ? "border-[#DC2626] focus:border-[#DC2626] focus:ring-[#DC2626]/20" : "border-[#E7E5E4]",
              leftElement ? "pl-9" : "",
              rightElement ? "pr-9" : "",
              className
            )}
            {...props}
          />
          {rightElement && (
            <span className="absolute right-2.5 flex items-center text-[#78716C]">
              {rightElement}
            </span>
          )}
        </div>
        {error ? (
          <p className="text-xs text-[#DC2626]" role="alert">
            {error}
          </p>
        ) : hint ? (
          <p className="text-xs text-[#78716C]">{hint}</p>
        ) : null}
      </div>
    );
  }
);

Input.displayName = "Input";
