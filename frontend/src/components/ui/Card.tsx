import type { HTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/utils";

export function Card({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "rounded-xl border border-[#E7E5E4] bg-white shadow-card transition-shadow duration-150",
        className
      )}
      {...props}
    />
  );
}

export function CardHeader({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("flex items-start justify-between gap-4 p-5 pb-3", className)} {...props} />;
}

export function CardTitle({ className, ...props }: HTMLAttributes<HTMLHeadingElement>) {
  return (
    <h3
      className={cn("font-heading text-base font-bold text-[#1C1917]", className)}
      {...props}
    />
  );
}

export function CardDescription({ className, ...props }: HTMLAttributes<HTMLParagraphElement>) {
  return <p className={cn("mt-0.5 text-sm text-[#78716C]", className)} {...props} />;
}

export function CardContent({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("p-5 pt-2", className)} {...props} />;
}

export function CardFooter({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn("flex items-center justify-between border-t border-[#E7E5E4] px-5 py-3", className)}
      {...props}
    />
  );
}

export interface StatCardProps {
  label: string;
  value: string | number;
  delta?: string;
  deltaTone?: "positive" | "negative" | "neutral";
  icon?: ReactNode;
}

export function StatCard({
  label,
  value,
  delta,
  deltaTone = "neutral",
  icon,
}: StatCardProps) {
  const deltaColor =
    deltaTone === "positive"
      ? "text-[#16A34A]"
      : deltaTone === "negative"
        ? "text-[#DC2626]"
        : "text-[#78716C]";

  return (
    <Card className="p-5 hover:shadow-elevated">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-[#78716C]">{label}</p>
          <p className="mt-2 font-heading text-2xl font-extrabold text-[#1C1917]">{value}</p>
          {delta && <p className={cn("mt-1 text-xs font-medium", deltaColor)}>{delta}</p>}
        </div>
        {icon && (
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#FFEDD5] text-[#F97316]">
            {icon}
          </div>
        )}
      </div>
    </Card>
  );
}
