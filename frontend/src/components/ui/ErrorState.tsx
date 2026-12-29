import { AlertCircle, RefreshCw } from "lucide-react";
import { Button } from "./Button";
import { Card } from "./Card";

export interface ErrorStateProps {
  title?: string;
  message: string;
  onRetry?: () => void;
}

export function ErrorState({
  title = "Something went wrong",
  message,
  onRetry,
}: ErrorStateProps) {
  return (
    <Card className="border-[#FCA5A5] bg-[#FEF2F2]/60 p-6">
      <div className="flex flex-col items-start gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#FEE2E2] text-[#DC2626]">
            <AlertCircle className="h-5 w-5" />
          </div>
          <div>
            <h3 className="font-heading text-sm font-bold text-[#1C1917]">{title}</h3>
            <p className="mt-0.5 text-sm text-[#78716C]">{message}</p>
          </div>
        </div>
        {onRetry && (
          <Button
            variant="outline"
            size="sm"
            onClick={onRetry}
            leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
          >
            Retry
          </Button>
        )}
      </div>
    </Card>
  );
}
