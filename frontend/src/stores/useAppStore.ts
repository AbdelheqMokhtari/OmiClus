import { create } from "zustand";

export type AppSection = "explorer" | "workspace" | "tuning" | "comparison" | "analysis";
export type EmbeddingMode = "split" | "spatial" | "umap" | "tsne" | "pca";

export interface TunedWorkspaceParams {
  k?: number;
  temperature?: number;
  embeddingDim?: number;
  maxIter?: number;
}

interface AppState {
  activeSection: AppSection;
  theme: "light" | "dark";
  sidebarCollapsed: boolean;
  selectedDatasetId: string;
  selectedResultId: string | null;
  selectedSpotId: string | null;
  embeddingMode: EmbeddingMode;
  overlayOpacity: number;
  pointSize: number;
  hiddenClusters: number[];
  spotSearch: string;
  comparisonResultIds: string[];
  tunedParams: TunedWorkspaceParams | null;

  setActiveSection: (section: AppSection) => void;
  toggleTheme: () => void;
  toggleSidebar: () => void;
  setSelectedDatasetId: (id: string) => void;
  setSelectedResultId: (id: string | null) => void;
  setSelectedSpotId: (id: string | null) => void;
  setEmbeddingMode: (mode: EmbeddingMode) => void;
  setOverlayOpacity: (opacity: number) => void;
  setPointSize: (size: number) => void;
  toggleClusterVisibility: (cluster: number) => void;
  resetHiddenClusters: () => void;
  setSpotSearch: (query: string) => void;
  setComparisonResultIds: (ids: string[]) => void;
  setTunedParams: (params: TunedWorkspaceParams | null) => void;
}

function getInitialTheme(): "light" | "dark" {
  try {
    const saved = localStorage.getItem("theme");
    if (saved === "light" || saved === "dark") return saved;
    if (window.matchMedia?.("(prefers-color-scheme: dark)").matches) return "dark";
  } catch {
    // ignore storage errors
  }
  return "light";
}

export const useAppStore = create<AppState>((set) => ({
  activeSection: "explorer",
  theme: getInitialTheme(),
  sidebarCollapsed: false,
  selectedDatasetId: "hln",
  selectedResultId: null,
  selectedSpotId: null,
  embeddingMode: "split",
  overlayOpacity: 72,
  pointSize: 7,
  hiddenClusters: [],
  spotSearch: "",
  comparisonResultIds: [],
  tunedParams: null,

  setActiveSection: (activeSection) => set({ activeSection }),
  toggleTheme: () =>
    set((s) => {
      const next = s.theme === "light" ? "dark" : "light";
      document.documentElement.classList.toggle("dark", next === "dark");
      try {
        localStorage.setItem("theme", next);
      } catch {
        // ignore storage errors
      }
      return { theme: next };
    }),
  toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
  setSelectedDatasetId: (selectedDatasetId) =>
    set({ selectedDatasetId, selectedSpotId: null, hiddenClusters: [], spotSearch: "" }),
  setSelectedResultId: (selectedResultId) =>
    set({ selectedResultId, selectedSpotId: null, hiddenClusters: [] }),
  setSelectedSpotId: (selectedSpotId) => set({ selectedSpotId }),
  setEmbeddingMode: (embeddingMode) => set({ embeddingMode }),
  setOverlayOpacity: (overlayOpacity) => set({ overlayOpacity }),
  setPointSize: (pointSize) => set({ pointSize }),
  toggleClusterVisibility: (cluster) =>
    set((s) => ({
      hiddenClusters: s.hiddenClusters.includes(cluster)
        ? s.hiddenClusters.filter((c) => c !== cluster)
        : [...s.hiddenClusters, cluster],
    })),
  resetHiddenClusters: () => set({ hiddenClusters: [] }),
  setSpotSearch: (spotSearch) => set({ spotSearch }),
  setComparisonResultIds: (comparisonResultIds) => set({ comparisonResultIds }),
  setTunedParams: (tunedParams) => set({ tunedParams }),
}));
