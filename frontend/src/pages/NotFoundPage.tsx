import { Link } from "react-router-dom";
import { Button, EmptyState } from "@/components/ui";
import { Compass } from "lucide-react";

export function NotFoundPage() {
  return (
    <EmptyState
      icon={<Compass className="h-6 w-6" />}
      title="Page not found"
      description="The route you requested does not exist in this GTMFlow workspace."
      action={
        <Link to="/">
          <Button>Return to Overview</Button>
        </Link>
      }
    />
  );
}
