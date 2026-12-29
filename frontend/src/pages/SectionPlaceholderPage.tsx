import { Link } from "react-router-dom";
import { ArrowLeft, Layers } from "lucide-react";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, StatusBadge } from "@/components/ui";

export interface SectionPlaceholderPageProps {
  title: string;
  description: string;
  phase: string;
}

export function SectionPlaceholderPage({
  title,
  description,
  phase,
}: SectionPlaceholderPageProps) {
  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="font-heading text-2xl font-extrabold tracking-tight text-[#1C1917]">
              {title}
            </h1>
            <StatusBadge variant="brand">{phase}</StatusBadge>
          </div>
          <p className="mt-1 text-sm text-[#78716C]">{description}</p>
        </div>
        <Link to="/">
          <Button variant="outline" leftIcon={<ArrowLeft className="h-4 w-4" />}>
            Back to Overview
          </Button>
        </Link>
      </div>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#FFEDD5] text-[#F97316]">
              <Layers className="h-5 w-5" />
            </div>
            <div>
              <CardTitle>{title} Workspace</CardTitle>
              <CardDescription>
                Connected to the GTMFlow design system and ready for backend API integration.
              </CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-[#78716C]">
            This view shares the unified GTMFlow layout, color tokens, typography, and reusable
            component library. Business logic and live endpoints will be wired in {phase}.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
