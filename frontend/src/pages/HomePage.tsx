import { useEffect, useState } from "react";
import { apiRequest, ApiClientError } from "@/services/apiClient";
import type { HealthResponse } from "@/types/api";

export function HomePage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    apiRequest<HealthResponse>("/api/v1/health")
      .then((data) => {
        if (active) {
          setHealth(data);
          setError(null);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setError(err instanceof ApiClientError ? err.message : "Unable to reach API");
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <section className="space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold tracking-tight text-white">
          GTMFlow — AI-Powered GTM Operations
        </h1>
        <p className="max-w-2xl text-slate-400">
          Monorepo scaffold initialized. Backend modular monolith, Celery worker, and React
          frontend are ready for Phase 1 implementation.
        </p>
      </div>

      <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-5">
        <h2 className="text-sm font-medium uppercase tracking-wider text-slate-400">
          Backend Health Status
        </h2>
        {health ? (
          <div className="mt-3 space-y-1 text-sm text-emerald-400">
            <p>
              Status: <span className="font-semibold">{health.status}</span> ({health.service})
            </p>
            <p className="text-slate-400">Environment: {health.environment}</p>
          </div>
        ) : error ? (
          <p className="mt-3 text-sm text-amber-400">API unreachable: {error}</p>
        ) : (
          <p className="mt-3 text-sm text-slate-400">Checking backend health...</p>
        )}
      </div>
    </section>
  );
}
