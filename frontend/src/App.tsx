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
    <div className="min-h-screen bg-surface text-ink transition-colors duration-150">
      {/* Top Scientific Header */}
      <header className="sticky top-0 z-30 flex h-15 items-center justify-between border-b border-line bg-card/95 px-5 backdrop-blur-sm transition-colors duration-150">
        <div className="flex items-center gap-3">
          <div className="h-8 w-8 rounded-lg border border-dashed border-line" aria-hidden="true" />
          <div className="text-sm font-semibold tracking-tight text-ink">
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
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors duration-150 ${
                  active
                    ? "bg-accent-soft text-accent font-semibold"
                    : "text-muted hover:bg-subtle hover:text-ink"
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
            className={`hidden rounded-full px-2.5 py-0.5 text-[11px] font-medium sm:inline-flex ${
              staticMode
                ? "bg-tertiary-soft text-tertiary"
                : "bg-accent-soft text-accent"
            }`}
          >
            {staticMode ? "Static Demo Mode" : "Connected"}
          </span>
          <button
            type="button"
            onClick={toggleTheme}
            aria-label={theme === "light" ? "Switch to Dark Graphite mode" : "Switch to Soft Mineral mode"}
            title={theme === "light" ? "Dark Graphite mode" : "Soft Mineral mode"}
            className="rounded-lg border border-line bg-card p-2 text-muted transition-colors duration-150 hover:bg-subtle hover:text-ink"
          >
            {theme === "light" ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
          </button>
        </div>
      </header>

      {/* Mobile Nav */}
      <div className="flex gap-1 overflow-x-auto border-b border-line bg-card px-3 py-1.5 md:hidden">
        {NAV_ITEMS.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            onClick={() => setActiveSection(id)}
            className={`shrink-0 rounded-lg px-2.5 py-1 text-xs font-medium transition-colors duration-150 ${
              activeSection === id
                ? "bg-accent-soft text-accent font-semibold"
                : "text-muted hover:text-ink"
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
