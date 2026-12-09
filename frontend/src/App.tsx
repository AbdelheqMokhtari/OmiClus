import React, { Suspense, lazy } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  BarChart3,
  Database,
  FlaskConical,
  GitCompare,
  Moon,
  Sun,
  Workflow,
} from "lucide-react";
import { useAppStore, type AppSection } from "@/stores/useAppStore";
import { isStaticMode } from "@/services/apiClient";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { LoadingSkeleton } from "@/components/LoadingSkeleton";

const DatasetExplorerPage = lazy(() =>
  import("@/pages/DatasetExplorerPage").then((m) => ({ default: m.DatasetExplorerPage }))
);
const ClusteringWorkspacePage = lazy(() =>
  import("@/pages/ClusteringWorkspacePage").then((m) => ({ default: m.ClusteringWorkspacePage }))
);
const MultiViewComparisonPage = lazy(() =>
  import("@/pages/MultiViewComparisonPage").then((m) => ({ default: m.MultiViewComparisonPage }))
);
const ClusterAnalysisPage = lazy(() =>
  import("@/pages/ClusterAnalysisPage").then((m) => ({ default: m.ClusterAnalysisPage }))
);
const ModelSelectionPage = lazy(() =>
  import("@/pages/ModelSelectionPage").then((m) => ({ default: m.ModelSelectionPage }))
);

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5 * 60 * 1000,
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
});

const NAV_ITEMS: Array<{ id: AppSection; label: string; icon: React.FC<{ className?: string }> }> = [
  { id: "explorer", label: "Dataset Explorer", icon: Database },
  { id: "workspace", label: "Workspace", icon: Workflow },
  { id: "tuning", label: "Optuna & K-Finding", icon: FlaskConical },
  { id: "comparison", label: "Multi-View Comparison", icon: GitCompare },
  { id: "analysis", label: "Cluster Analysis", icon: BarChart3 },
];

const Shell: React.FC = () => {
  const { activeSection, setActiveSection, theme, toggleTheme } = useAppStore();
  const staticMode = isStaticMode();

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      {/* Top Scientific Header */}
      <header className="sticky top-0 z-30 flex h-15 items-center justify-between border-b border-slate-200 bg-white/95 px-4 backdrop-blur dark:border-slate-800 dark:bg-slate-900/95">
        <div className="flex items-center gap-3">
          <div className="h-8 w-8 rounded-xl border border-dashed border-slate-300 dark:border-slate-700" aria-hidden="true" />
          <div className="text-sm font-bold tracking-tight text-slate-900 dark:text-white">
            TBD
          </div>
        </div>

        <nav className="hidden items-center gap-1 md:flex" aria-label="Primary navigation">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const active = activeSection === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => setActiveSection(id)}
                className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                  active
                    ? "bg-teal-50 text-teal-800 dark:bg-teal-950/60 dark:text-teal-300"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span>{label}</span>
              </button>
            );
          })}
        </nav>

        <div className="flex items-center gap-2.5">
          <span
            className={`hidden rounded-full px-2.5 py-0.5 text-[11px] font-semibold sm:inline-flex ${
              staticMode
                ? "bg-amber-50 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
                : "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300"
            }`}
          >
            {staticMode ? "Static Demo Mode" : "Connected"}
          </span>
          <button
            type="button"
            onClick={toggleTheme}
            aria-label="Toggle theme"
            className="rounded-xl border border-slate-200 p-2 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            {theme === "light" ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
          </button>
        </div>
      </header>

      {/* Mobile Nav */}
      <div className="flex gap-1 overflow-x-auto border-b border-slate-200 bg-white px-3 py-1.5 md:hidden dark:border-slate-800 dark:bg-slate-900">
        {NAV_ITEMS.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            onClick={() => setActiveSection(id)}
            className={`shrink-0 rounded-lg px-2.5 py-1 text-xs font-semibold ${
              activeSection === id
                ? "bg-teal-50 text-teal-800 dark:bg-teal-950/60 dark:text-teal-300"
                : "text-slate-600 dark:text-slate-400"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Main View */}
      <ErrorBoundary>
        <Suspense
          fallback={
            <div className="mx-auto max-w-7xl p-6">
              <LoadingSkeleton className="h-96" />
            </div>
          }
        >
          {activeSection === "explorer" && <DatasetExplorerPage />}
          {activeSection === "workspace" && <ClusteringWorkspacePage />}
          {activeSection === "tuning" && <ModelSelectionPage />}
          {activeSection === "comparison" && <MultiViewComparisonPage />}
          {activeSection === "analysis" && <ClusterAnalysisPage />}
        </Suspense>
      </ErrorBoundary>
    </div>
  );
};

export const App: React.FC = () => (
  <QueryClientProvider client={queryClient}>
    <Shell />
  </QueryClientProvider>
);

export default App;
