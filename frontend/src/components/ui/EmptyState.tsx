import type { ReactNode } from "react";
import { Card } from "./Card";

export interface EmptyStateProps {
  icon: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
}

export function EmptyState({ icon, title, description, action }: EmptyStateProps) {
  return (
    <Card className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#FFEDD5] text-[#F97316]">
        {icon}
      </div>
      <h3 className="mt-4 font-heading text-base font-bold text-[#1C1917]">{title}</h3>
      <p className="mt-1.5 max-w-sm text-sm text-[#78716C]">{description}</p>
      {action && <div className="mt-5">{action}</div>}
    </Card>
  );
}
