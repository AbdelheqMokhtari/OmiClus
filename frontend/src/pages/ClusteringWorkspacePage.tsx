import React, { useEffect, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  ChevronLeft,
  ChevronRight,
  Download,
  Loader2,
  Play,
  RotateCcw,
  Save,
  Search,
  Sliders,
} from "lucide-react";
import type { Data, Layout } from "plotly.js";
import { api, isStaticMode } from "@/services/apiClient";
import { useAppStore } from "@/stores/useAppStore";
import { formatMetricWithStd, getClusterColor } from "@/utils/colors";
import { PlotlyChart } from "@/components/PlotlyChart";
import { SampleInspector } from "@/components/SampleInspector";
import { LoadingSkeleton } from "@/components/LoadingSkeleton";

export const ClusteringWorkspacePage: React.FC = () => {
  const queryClient = useQueryClient();
  const {
    selectedDatasetId,
    setSelectedDatasetId,
    selectedResultId,
    setSelectedResultId,
    selectedSpotId,
    setSelectedSpotId,
    setActiveSection,
    sidebarCollapsed,
    toggleSidebar,
    embeddingMode,
    setEmbeddingMode,
    overlayOpacity,
    setOverlayOpacity,
    pointSize,
    setPointSize,
    hiddenClusters,
    toggleClusterVisibility,
    resetHiddenClusters,
    spotSearch,
    setSpotSearch,
    tunedParams,
    setTunedParams,
    theme,
  } = useAppStore();

  const staticMode = isStaticMode();

  const { data: datasets } = useQuery({
    queryKey: ["datasets"],
    queryFn: api.listDatasets,
  });

  const { data: datasetDetail } = useQuery({
    queryKey: ["dataset-detail", selectedDatasetId],
    queryFn: () => api.getDatasetDetail(selectedDatasetId),
  });

  const { data: customViews } = useQuery({
    queryKey: ["custom-views", selectedDatasetId],
    queryFn: () => api.listCustomViews(selectedDatasetId),
  });

  // LMGEC configuration state
  const [k, setK] = useState<number>(10);
  const [nRuns, setNRuns] = useState<number>(1);
  const [selectedViews, setSelectedViews] = useState<string[]>([]);
  const [temperature, setTemperature] = useState<number>(10.0);
  const [embeddingDim, setEmbeddingDim] = useState<number>(11);
  const [customP, setCustomP] = useState<boolean>(false);
  const [maxIter, setMaxIter] = useState<number>(30);
  const [seedInput, setSeedInput] = useState<string>("");
  const [showLmgecParams, setShowLmgecParams] = useState(true);
  const [splitSecondary, setSplitSecondary] = useState<"umap" | "tsne" | "pca">("umap");
  const [compareWithRef, setCompareWithRef] = useState(false);

  const [isRunning, setIsRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [savingResult, setSavingResult] = useState(false);

  const availableViewOptions = useMemo(
    () => (customViews ?? []).map((v) => v.name),
    [customViews]
  );

  useEffect(() => {
    if (!datasetDetail) return;
    setK(datasetDetail.default_k);
    setEmbeddingDim(datasetDetail.default_k + 1);
    setCustomP(false);
  }, [datasetDetail]);

  useEffect(() => {
    if (!tunedParams) return;
    if (tunedParams.k !== undefined) setK(tunedParams.k);
    if (tunedParams.temperature !== undefined) setTemperature(tunedParams.temperature);
    if (tunedParams.embeddingDim !== undefined) {
      setCustomP(true);
      setEmbeddingDim(tunedParams.embeddingDim);
    }
    if (tunedParams.maxIter !== undefined) setMaxIter(tunedParams.maxIter);
    setTunedParams(null);
  }, [tunedParams, setTunedParams]);

  useEffect(() => {
    if (!customP) setEmbeddingDim(k + 1);
  }, [k, customP]);

  useEffect(() => {
    setSelectedViews(availableViewOptions);
  }, [availableViewOptions]);

  const { data: result, isLoading: resultLoading } = useQuery({
    queryKey: ["clustering-result", selectedResultId],
    queryFn: () => api.getResult(selectedResultId!),
    enabled: Boolean(selectedResultId),
  });

  const handleToggleView = (viewName: string) => {
    setSelectedViews((prev) =>
      prev.includes(viewName)
        ? prev.length > 1
          ? prev.filter((v) => v !== viewName)
          : prev
        : [...prev, viewName]
    );
  };

  const handleRunClustering = async () => {
    if (staticMode || !selectedViews.length) return;
    setIsRunning(true);
    setRunError(null);
    try {
      const res = await api.runClustering({
        dataset_id: selectedDatasetId,
        k,
        selected_views: selectedViews,
        dimensions: 32,
        max_features: 2000,
        neighbors: 6,
        graph_type: "knn",
        normalization: "auto",
        patch_radius: 32,
        temperature,
        embedding_dim: embeddingDim,
        max_iter: maxIter,
        tolerance: 1e-6,
        seed: seedInput.trim() === "" ? null : Number(seedInput),
        n_runs: nRuns,
      });
      queryClient.setQueryData(["clustering-result", res.result_id], res);
      await queryClient.invalidateQueries({ queryKey: ["experiments"] });
      setSelectedResultId(res.result_id);
    } catch (err) {
      setRunError(err instanceof Error ? err.message : "Clustering failed");
    } finally {
      setIsRunning(false);
    }
  };

  const handleReset = () => {
    if (datasetDetail) {
      setK(datasetDetail.default_k);
    }
    setSelectedViews(availableViewOptions);
    setNRuns(1);
    setTemperature(10.0);
    setEmbeddingDim(k + 1);
    setCustomP(false);
    setMaxIter(30);
    setSeedInput("");
    resetHiddenClusters();
    setSpotSearch("");
  };

  const selectedSpotIndex = useMemo(() => {
    if (!result || !selectedSpotId) return -1;
    return result.spot_ids.indexOf(selectedSpotId);
  }, [result, selectedSpotId]);

  const selectedCluster =
    selectedSpotIndex >= 0 && result ? result.labels[selectedSpotIndex] : null;
  const selectedColorIndex =
    selectedCluster !== null && result
      ? (result.cluster_color_indices?.[selectedCluster] ?? selectedCluster)
      : null;
  const selectedRefLabel =
    selectedSpotIndex >= 0 && result?.reference_labels
      ? result.reference_labels[selectedSpotIndex]
      : null;

  const buildPlot = useMemo(() => {
    return (
      mode: "spatial" | "umap" | "tsne" | "pca",
      colorBy: "predicted" | "reference" = "predicted"
    ): { traces: Data[]; layout: Partial<Layout> } | null => {
      if (!result) return null;
      const isDark = theme === "dark";
      const useImageCoords =
        mode === "spatial" &&
        Boolean(datasetDetail?.has_image) &&
        Boolean(result.image_coords);
      const coords =
        mode === "spatial"
          ? useImageCoords
            ? result.image_coords!
            : result.spatial_coords
          : mode === "umap"
            ? (result.umap_coords?.length ? result.umap_coords : result.tsne_coords)
            : mode === "tsne"
              ? result.tsne_coords
              : result.pca_coords;

      const searchLower = spotSearch.trim().toLowerCase();
      const traces: Data[] = [];

      if (colorBy === "reference" && result.reference_labels) {
        const refClasses = Array.from(
          new Set(result.reference_labels.filter((x): x is string => Boolean(x)))
        ).sort((a, b) => (/^\d+$/.test(a) && /^\d+$/.test(b) ? Number(a) - Number(b) : a.localeCompare(b)));
        refClasses.forEach((refName, refIdx) => {
          const xs: number[] = [];
          const ys: number[] = [];
          const customdata: string[] = [];
          const text: string[] = [];
          for (let i = 0; i < result.n_spots; i++) {
            if (result.reference_labels![i] !== refName) continue;
            const sid = result.spot_ids[i];
            if (searchLower && !sid.toLowerCase().includes(searchLower)) continue;
            xs.push(coords[i][0]);
            ys.push(coords[i][1]);
            customdata.push(sid);
            text.push(`Spot: ${sid}<br>Reference: ${refName}<br>Predicted: Domain ${result.labels[i] + 1}`);
          }
          if (xs.length) {
            traces.push({
              type: "scattergl",
              mode: "markers",
              name: `Ref ${refName}`,
              x: xs,
              y: ys,
              customdata,
              text,
              hoverinfo: "text",
              marker: {
                color: getClusterColor(refIdx),
                size: pointSize,
                opacity: mode === "spatial" ? Math.max(0.2, overlayOpacity / 100) : 0.85,
              },
            });
          }
        });
      } else {
        const uniqueClusters = Array.from(new Set(result.labels)).sort((a, b) => a - b);
        for (const c of uniqueClusters) {
          if (hiddenClusters.includes(c)) continue;
          const xs: number[] = [];
          const ys: number[] = [];
          const customdata: string[] = [];
          const text: string[] = [];

          for (let i = 0; i < result.n_spots; i++) {
            if (result.labels[i] !== c) continue;
            const sid = result.spot_ids[i];
            if (searchLower && !sid.toLowerCase().includes(searchLower)) continue;
            xs.push(coords[i][0]);
            ys.push(coords[i][1]);
            customdata.push(sid);
            const ref = result.reference_labels?.[i];
            text.push(
              ref
                ? `Spot: ${sid}<br>Domain: ${c + 1}<br>Reference: ${ref}`
                : `Spot: ${sid}<br>Domain: ${c + 1}`
            );
          }

          if (xs.length === 0) continue;
          const alignedColor = getClusterColor(result.cluster_color_indices?.[c] ?? c);
          traces.push({
            type: "scattergl",
            mode: "markers",
            name: `Domain ${c + 1}`,
            x: xs,
            y: ys,
            customdata,
            text,
            hoverinfo: "text",
            marker: {
              color: alignedColor,
              size: pointSize,
              opacity: mode === "spatial" ? Math.max(0.2, overlayOpacity / 100) : 0.85,
            },
          });
        }
      }

      if (selectedSpotIndex >= 0) {
        traces.push({
          type: "scattergl",
          mode: "markers",
          name: "Selected Spot",
          x: [coords[selectedSpotIndex][0]],
          y: [coords[selectedSpotIndex][1]],
          customdata: [result.spot_ids[selectedSpotIndex]],
          hoverinfo: "skip",
          marker: {
            color: "#FFFFFF",
            size: pointSize + 6,
            line: { color: "#0F172A", width: 2.5 },
          },
          showlegend: false,
        });
      }

      const modeTitle =
        mode === "spatial"
          ? "Spatial Tissue"
          : mode === "umap"
            ? "UMAP Embedding"
            : mode === "tsne"
              ? "t-SNE Embedding"
              : "PCA Embedding";

      const layout: Partial<Layout> = {
        title: {
          text: `${modeTitle} · ${colorBy === "reference" ? "Reference Domains" : "Predicted Domains"}`,
          font: { size: 12 },
        },
        margin: { t: 32, r: 12, b: 36, l: 42 },
        paper_bgcolor: "transparent",
        plot_bgcolor: isDark ? "#0F172A" : "#F8FAFC",
        font: { color: isDark ? "#E2E8F0" : "#0F172A", size: 11 },
        hovermode: "closest",
        showlegend: false,
        xaxis: {
          title: mode === "spatial" ? "x" : mode === "umap" ? "UMAP 1" : mode === "tsne" ? "t-SNE 1" : "PC 1",
          gridcolor: isDark ? "#1E293B" : "#E2E8F0",
          zeroline: false,
        },
        yaxis: {
          title: mode === "spatial" ? "y" : mode === "umap" ? "UMAP 2" : mode === "tsne" ? "t-SNE 2" : "PC 2",
          gridcolor: isDark ? "#1E293B" : "#E2E8F0",
          zeroline: false,
          autorange: mode === "spatial" ? "reversed" : true,
          scaleanchor: mode === "spatial" ? "x" : undefined,
        },
      };

      if (useImageCoords && datasetDetail?.image_dimensions) {
        const [w, h] = datasetDetail.image_dimensions;
        layout.images = [
          {
            source: api.getDatasetImageUrl(datasetDetail.id, "lowres"),
            xref: "x",
            yref: "y",
            x: 0,
            y: 0,
            sizex: w,
            sizey: h,
            sizing: "stretch",
            opacity: Math.max(0.05, 1 - overlayOpacity / 100),
            layer: "below",
          },
        ];
      }

      return { traces, layout };
    };
  }, [
    result,
    datasetDetail,
    overlayOpacity,
    pointSize,
    hiddenClusters,
    spotSearch,
    selectedSpotIndex,
    theme,
  ]);

  const spatialPlot = useMemo(() => buildPlot("spatial", "predicted"), [buildPlot]);
  const umapPlot = useMemo(() => buildPlot("umap", "predicted"), [buildPlot]);
  const tsnePlot = useMemo(() => buildPlot("tsne", "predicted"), [buildPlot]);
  const pcaPlot = useMemo(() => buildPlot("pca", "predicted"), [buildPlot]);
  const singleMode = embeddingMode === "split" ? "spatial" : embeddingMode;
  const activePredPlot = useMemo(() => buildPlot(singleMode, "predicted"), [buildPlot, singleMode]);
  const activeRefPlot = useMemo(
    () => (compareWithRef && result?.reference_labels_available ? buildPlot(singleMode, "reference") : null),
    [buildPlot, singleMode, compareWithRef, result?.reference_labels_available]
  );

  return (
    <div className="flex h-[calc(100vh-3.75rem)] overflow-hidden">
      {/* LEFT SIDEBAR: Simple, Clean Experiment Controls */}
      <aside
        className={`relative flex shrink-0 flex-col border-r border-slate-200 bg-white transition-all duration-200 dark:border-slate-800 dark:bg-slate-900 ${
          sidebarCollapsed ? "w-12" : "w-80"
        }`}
      >
        <button
          type="button"
          onClick={toggleSidebar}
          aria-label={sidebarCollapsed ? "Expand controls sidebar" : "Collapse controls sidebar"}
          className="absolute -right-3 top-4 z-10 flex h-6 w-6 items-center justify-center rounded-full border border-slate-200 bg-white text-slate-600 shadow-sm hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
        >
          {sidebarCollapsed ? <ChevronRight className="h-3.5 w-3.5" /> : <ChevronLeft className="h-3.5 w-3.5" />}
        </button>

        {!sidebarCollapsed && (
          <div className="flex-1 space-y-4 overflow-y-auto p-4 text-xs">
            {/* Dataset selection */}
            <div>
              <label className="block text-[11px] font-semibold uppercase tracking-wider text-teal-700 dark:text-teal-400">
                1. Dataset
              </label>
              <select
                value={selectedDatasetId}
                onChange={(e) => {
                  setSelectedDatasetId(e.target.value);
                  setSelectedResultId(null);
                }}
                className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-800 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              >
                {datasets?.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.title}
                  </option>
                ))}
              </select>
              {datasetDetail && (
                <div className="mt-2 grid grid-cols-2 gap-1.5 text-[11px]">
                  <div className="rounded-lg bg-slate-50 px-2.5 py-1.5 dark:bg-slate-800/60">
                    <span className="text-slate-400">Spots:</span>{" "}
                    <span className="font-mono font-semibold text-slate-800 dark:text-slate-200">
                      {datasetDetail.n_spots.toLocaleString()}
                    </span>
                  </div>
                  <div className="rounded-lg bg-slate-50 px-2.5 py-1.5 dark:bg-slate-800/60">
                    <span className="text-slate-400">Genes:</span>{" "}
                    <span className="font-mono font-semibold text-slate-800 dark:text-slate-200">
                      {datasetDetail.n_rna_features.toLocaleString()}
                    </span>
                  </div>
                  <div className="rounded-lg bg-slate-50 px-2.5 py-1.5 dark:bg-slate-800/60">
                    <span className="text-slate-400">Omics:</span>{" "}
                    <span className="font-mono font-semibold uppercase text-slate-800 dark:text-slate-200">
                      {datasetDetail.extra_omics.length ? datasetDetail.extra_omics.join("+") : "RNA"}
                    </span>
                  </div>
                  <div className="rounded-lg bg-slate-50 px-2.5 py-1.5 dark:bg-slate-800/60">
                    <span className="text-slate-400">Image:</span>{" "}
                    <span className="font-semibold text-slate-800 dark:text-slate-200">
                      {datasetDetail.has_image ? "Yes" : "No"}
                    </span>
                  </div>
                </div>
              )}
            </div>

            {/* Modality / View Checkboxes from Dataset Explorer */}
            <div>
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-teal-700 dark:text-teal-400">
                  2. Views to Combine
                </span>
                <span className="text-[11px] text-slate-400">{selectedViews.length} active</span>
              </div>
              {availableViewOptions.length === 0 ? (
                <div className="mt-2 rounded-xl border border-dashed border-slate-300 bg-slate-50 p-3 text-[11px] text-slate-600 dark:border-slate-700 dark:bg-slate-800/40 dark:text-slate-300">
                  No views created for this dataset yet.
                  <button
                    type="button"
                    onClick={() => setActiveSection("explorer")}
                    className="mt-2 block w-full rounded-lg bg-teal-700 px-2.5 py-1.5 text-center font-semibold text-white hover:bg-teal-800"
                  >
                    Create Views in Explorer →
                  </button>
                </div>
              ) : (
                <div className="mt-1.5 space-y-1.5">
                  {availableViewOptions.map((view) => {
                    const checked = selectedViews.includes(view);
                    return (
                      <label
                        key={view}
                        className={`flex cursor-pointer items-center gap-2 rounded-lg border px-2.5 py-1.5 transition ${
                          checked
                            ? "border-teal-600 bg-teal-50/70 text-teal-900 dark:border-teal-500 dark:bg-teal-950/40 dark:text-teal-200"
                            : "border-slate-200 bg-white text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400"
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          disabled={staticMode}
                          onChange={() => handleToggleView(view)}
                          className="accent-teal-700"
                        />
                        <span className="truncate font-mono text-[11px] font-semibold">{view}</span>
                      </label>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Number of clusters K */}
            <div>
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-teal-700 dark:text-teal-400">
                  3. Domains (K)
                </span>
                <span className="font-mono text-xs font-bold text-teal-700 dark:text-teal-400">
                  {k}
                </span>
              </div>
              <input
                type="range"
                min={2}
                max={25}
                value={k}
                disabled={staticMode}
                onChange={(e) => setK(Number(e.target.value))}
                className="mt-1.5 w-full accent-teal-700"
              />
            </div>

            {/* Number of Runs for Robustness */}
            <div>
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-teal-700 dark:text-teal-400">
                  4. Runs (Mean ± Std)
                </span>
                <span className="font-mono text-xs font-bold text-teal-700 dark:text-teal-400">
                  {nRuns}
                </span>
              </div>
              <input
                type="range"
                min={1}
                max={20}
                value={nRuns}
                disabled={staticMode}
                onChange={(e) => setNRuns(Number(e.target.value))}
                className="mt-1.5 w-full accent-teal-700"
              />
            </div>

            {/* LMGEC Hyperparameters Only */}
            <div className="space-y-2 border-t border-slate-100 pt-3 dark:border-slate-800">
              <button
                type="button"
                onClick={() => setShowLmgecParams(!showLmgecParams)}
                className="flex w-full items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200"
              >
                <span className="flex items-center gap-1.5">
                  <Sliders className="h-3.5 w-3.5" />
                  <span>LMGEC</span>
                </span>
                <span>{showLmgecParams ? "−" : "+"}</span>
              </button>

              {showLmgecParams && (
                <div className="grid grid-cols-2 gap-2 pt-1">
                  <div>
                    <label className="text-[11px] text-slate-500">Temperature</label>
                    <input
                      type="number"
                      step="0.5"
                      min={0.1}
                      value={temperature}
                      disabled={staticMode}
                      onChange={(e) => setTemperature(Number(e.target.value))}
                      className="mt-1 w-full rounded-lg border border-slate-200 px-2 py-1 font-mono dark:border-slate-700 dark:bg-slate-800"
                    />
                  </div>
                  <div title="Embedding dimension p (default K + 1)">
                    <label className="text-[11px] text-slate-500">Embedding Dim (p)</label>
                    <input
                      type="number"
                      min={2}
                      max={256}
                      value={embeddingDim}
                      disabled={staticMode}
                      onChange={(e) => {
                        setCustomP(true);
                        setEmbeddingDim(Number(e.target.value));
                      }}
                      className="mt-1 w-full rounded-lg border border-slate-200 px-2 py-1 font-mono dark:border-slate-700 dark:bg-slate-800"
                    />
                  </div>
                  <div>
                    <label className="text-[11px] text-slate-500">Max Iterations</label>
                    <input
                      type="number"
                      min={1}
                      max={500}
                      value={maxIter}
                      disabled={staticMode}
                      onChange={(e) => setMaxIter(Number(e.target.value))}
                      className="mt-1 w-full rounded-lg border border-slate-200 px-2 py-1 font-mono dark:border-slate-700 dark:bg-slate-800"
                    />
                  </div>
                  <div>
                    <label className="text-[11px] text-slate-500">Seed (optional)</label>
                    <input
                      type="number"
                      min={0}
                      value={seedInput}
                      placeholder="Random"
                      disabled={staticMode}
                      onChange={(e) => setSeedInput(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-200 px-2 py-1 font-mono dark:border-slate-700 dark:bg-slate-800"
                    />
                  </div>
                </div>
              )}
            </div>

            {/* Run Clustering Primary Action */}
            <div className="space-y-2 pt-1">
              {staticMode ? (
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-2.5 text-[11px] text-amber-900 dark:border-amber-900/50 dark:bg-amber-950/40 dark:text-amber-200">
                  <strong>Static Demo Mode:</strong> Start the FastAPI backend to run custom configurations live.
                </div>
              ) : (
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={isRunning || selectedViews.length === 0}
                    onClick={handleRunClustering}
                    className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-teal-700 px-3 py-2.5 font-semibold text-white shadow-sm transition hover:bg-teal-800 disabled:opacity-60"
                  >
                    {isRunning ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        <span>Clustering…</span>
                      </>
                    ) : (
                      <>
                        <Play className="h-3.5 w-3.5" />
                        <span>Run Spatial Clustering</span>
                      </>
                    )}
                  </button>
                  <button
                    type="button"
                    onClick={handleReset}
                    title="Reset parameters"
                    className="rounded-xl border border-slate-200 px-2.5 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
                  >
                    <RotateCcw className="h-4 w-4" />
                  </button>
                </div>
              )}

              {runError && (
                <div className="rounded-xl bg-red-50 p-2.5 text-[11px] text-red-700 dark:bg-red-950/40 dark:text-red-300">
                  {runError}
                </div>
              )}
            </div>
          </div>
        )}
      </aside>

      {/* CENTRAL WORKSPACE: Interactive Spatial + Embedding Visualization */}
      <main className="flex min-w-0 flex-1 flex-col gap-3 overflow-y-auto p-4">
        {/* Top Toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200/90 bg-white px-4 py-2.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-1 rounded-xl bg-slate-100 p-1 dark:bg-slate-800">
              {(
                [
                  { id: "split", label: "Split" },
                  { id: "spatial", label: "Spatial" },
                  { id: "umap", label: "UMAP" },
                  { id: "tsne", label: "t-SNE" },
                  { id: "pca", label: "PCA" },
                ] as const
              ).map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setEmbeddingMode(m.id)}
                  className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                    embeddingMode === m.id
                      ? "bg-white text-teal-700 shadow-sm dark:bg-slate-900 dark:text-teal-400"
                      : "text-slate-600 hover:text-slate-900 dark:text-slate-400"
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>

            {embeddingMode === "split" && (
              <select
                aria-label="Split right panel embedding"
                value={splitSecondary}
                onChange={(e) => setSplitSecondary(e.target.value as typeof splitSecondary)}
                className="rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-xs font-medium text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
              >
                <option value="umap">+ UMAP</option>
                <option value="tsne">+ t-SNE</option>
                <option value="pca">+ PCA</option>
              </select>
            )}

            {embeddingMode !== "split" && result?.reference_labels_available && (
              <button
                type="button"
                onClick={() => setCompareWithRef(!compareWithRef)}
                className={`rounded-xl border px-2.5 py-1 text-xs font-semibold transition ${
                  compareWithRef
                    ? "border-violet-600 bg-violet-50 text-violet-800 dark:border-violet-500 dark:bg-violet-950/50 dark:text-violet-200"
                    : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
                }`}
              >
                Compare w/ Reference
              </button>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs">
            <div className="relative">
              <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
              <input
                type="text"
                value={spotSearch}
                onChange={(e) => setSpotSearch(e.target.value)}
                placeholder="Find spot ID…"
                className="w-36 rounded-lg border border-slate-200 bg-slate-50 py-1 pl-7 pr-2 text-xs focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800"
              />
            </div>

            {datasetDetail?.has_image && embeddingMode !== "tsne" && embeddingMode !== "pca" && (
              <label className="flex items-center gap-1.5 text-[11px] text-slate-600 dark:text-slate-300">
                <span>Overlay</span>
                <input
                  type="range"
                  min={10}
                  max={100}
                  value={overlayOpacity}
                  onChange={(e) => setOverlayOpacity(Number(e.target.value))}
                  className="w-16 accent-teal-700"
                />
              </label>
            )}

            <label className="flex items-center gap-1.5 text-[11px] text-slate-600 dark:text-slate-300">
              <span>Size</span>
              <input
                type="range"
                min={3}
                max={16}
                value={pointSize}
                onChange={(e) => setPointSize(Number(e.target.value))}
                className="w-16 accent-teal-700"
              />
            </label>

            {result && !staticMode && (
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  disabled={savingResult || result.saved_to_disk}
                  onClick={async () => {
                    setSavingResult(true);
                    try {
                      const saved = await api.saveExperiment(result.result_id);
                      queryClient.setQueryData(["clustering-result", result.result_id], saved);
                      await queryClient.invalidateQueries({ queryKey: ["experiments"] });
                    } finally {
                      setSavingResult(false);
                    }
                  }}
                  className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] font-semibold transition ${
                    result.saved_to_disk
                      ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300"
                      : "border-teal-200 bg-teal-50 text-teal-700 hover:bg-teal-100 dark:border-teal-800 dark:bg-teal-950/40 dark:text-teal-300"
                  }`}
                >
                  <Save className="h-3 w-3" />
                  <span>{result.saved_to_disk ? "Saved" : savingResult ? "Saving…" : "Keep Run"}</span>
                </button>
                <a
                  href={api.getExportUrl(result.result_id, "csv")}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200"
                >
                  <Download className="h-3 w-3" />
                  <span>CSV</span>
                </a>
                {!result.is_precomputed && (
                  <a
                    href={api.getExportUrl(result.result_id, "mat")}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200"
                  >
                    <Download className="h-3 w-3" />
                    <span>MAT</span>
                  </a>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Plot Canvas + Cluster Filter Legend */}
        <div className="flex min-h-[400px] flex-1 flex-col rounded-2xl border border-slate-200/90 bg-white p-3 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          {resultLoading ? (
            <LoadingSkeleton className="h-full min-h-[360px]" />
          ) : result && spatialPlot && umapPlot && tsnePlot && pcaPlot && activePredPlot ? (
            <>
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2 px-1">
                <div className="flex items-center gap-2">
                  <span className="rounded-md bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold uppercase text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300">
                    LMGEC Run
                  </span>
                  <span className="text-xs font-semibold text-slate-800 dark:text-slate-100">
                    {result.title}
                  </span>
                </div>
                <span className="font-mono text-[11px] text-slate-500">
                  {result.n_spots.toLocaleString()} spots · K={result.k} ·{" "}
                  {result.elapsed_seconds?.toFixed(2) ?? "—"}s
                </span>
              </div>

              {embeddingMode === "split" ? (
                <div className="grid min-h-[340px] flex-1 gap-3 lg:grid-cols-2">
                  <PlotlyChart
                    data={spatialPlot.traces}
                    layout={spatialPlot.layout}
                    onPointClick={(pt) => {
                      if (typeof pt.customdata === "string") setSelectedSpotId(pt.customdata);
                    }}
                  />
                  <PlotlyChart
                    data={
                      splitSecondary === "umap"
                        ? umapPlot.traces
                        : splitSecondary === "tsne"
                          ? tsnePlot.traces
                          : pcaPlot.traces
                    }
                    layout={
                      splitSecondary === "umap"
                        ? umapPlot.layout
                        : splitSecondary === "tsne"
                          ? tsnePlot.layout
                          : pcaPlot.layout
                    }
                    onPointClick={(pt) => {
                      if (typeof pt.customdata === "string") setSelectedSpotId(pt.customdata);
                    }}
                  />
                </div>
              ) : activeRefPlot ? (
                <div className="grid min-h-[340px] flex-1 gap-3 lg:grid-cols-2">
                  <PlotlyChart
                    data={activePredPlot.traces}
                    layout={activePredPlot.layout}
                    onPointClick={(pt) => {
                      if (typeof pt.customdata === "string") setSelectedSpotId(pt.customdata);
                    }}
                  />
                  <PlotlyChart
                    data={activeRefPlot.traces}
                    layout={activeRefPlot.layout}
                    onPointClick={(pt) => {
                      if (typeof pt.customdata === "string") setSelectedSpotId(pt.customdata);
                    }}
                  />
                </div>
              ) : (
                <div className="min-h-[340px] flex-1">
                  <PlotlyChart
                    data={activePredPlot.traces}
                    layout={activePredPlot.layout}
                    onPointClick={(pt) => {
                      if (typeof pt.customdata === "string") setSelectedSpotId(pt.customdata);
                    }}
                  />
                </div>
              )}

              {/* Interactive Cluster Filter Pills */}
              <div className="mt-2 flex flex-wrap items-center gap-1.5 border-t border-slate-100 pt-2 dark:border-slate-800">
                <span className="mr-1 text-[11px] font-medium text-slate-500">Domains:</span>
                {result.cluster_sizes.map(({ cluster: c }) => {
                  const hidden = hiddenClusters.includes(c);
                  const alignedColor = getClusterColor(result.cluster_color_indices?.[c] ?? c);
                  const matchedRef = result.matched_reference_labels?.[c];
                  return (
                    <button
                      key={c}
                      type="button"
                      onClick={() => toggleClusterVisibility(c)}
                      title={matchedRef ? `Hungarian matched to Ref: ${matchedRef}` : undefined}
                      className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium transition ${
                        hidden
                          ? "border-slate-200 bg-slate-50 text-slate-400 line-through dark:border-slate-800 dark:bg-slate-800"
                          : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                      }`}
                    >
                      <span
                        className="h-2 w-2 rounded-full"
                        style={{ backgroundColor: alignedColor, opacity: hidden ? 0.3 : 1 }}
                      />
                      <span>{matchedRef ? `${c + 1} (${matchedRef})` : `${c + 1}`}</span>
                    </button>
                  );
                })}
                {hiddenClusters.length > 0 && (
                  <button
                    type="button"
                    onClick={resetHiddenClusters}
                    className="ml-1 text-[11px] font-semibold text-teal-700 hover:underline dark:text-teal-400"
                  >
                    Show all
                  </button>
                )}
              </div>
            </>
          ) : (
            <div className="flex h-full flex-col items-center justify-center gap-4 p-6 text-center">
              {datasetDetail?.has_image && (
                <img
                  src={api.getDatasetImageUrl(datasetDetail.id, "lowres")}
                  alt={`${datasetDetail.title} tissue preview`}
                  className="max-h-64 rounded-xl border border-slate-200 object-contain shadow-sm dark:border-slate-800"
                />
              )}
              <div className="max-w-md space-y-1.5">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
                  {datasetDetail?.title ?? selectedDatasetId} · Ready for Clustering
                </h3>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Select the views and number of domains (K) in the left sidebar, then click{" "}
                  <strong className="text-teal-700 dark:text-teal-400">Run Spatial Clustering</strong>{" "}
                  to compute and inspect spatial domains.
                </p>
              </div>
            </div>
          )}
        </div>

        {/* Bottom Scientific Telemetry: Metrics + Alpha Weights */}
        {result && (
          <div className="grid gap-3 md:grid-cols-2">
            <div className="rounded-2xl border border-slate-200/90 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="mb-2 flex items-center justify-between text-xs font-semibold text-slate-800 dark:text-slate-200">
                <div className="flex items-center gap-1.5">
                  <Activity className="h-3.5 w-3.5 text-teal-600" />
                  <span>Evaluation Metrics</span>
                </div>
                {(result.n_runs ?? 1) > 1 && (
                  <span className="rounded bg-teal-50 px-1.5 py-0.5 font-mono text-[10px] text-teal-700 dark:bg-teal-950/60 dark:text-teal-300">
                    {result.n_runs} runs (mean ± std)
                  </span>
                )}
              </div>
              <div className="grid grid-cols-4 gap-2 text-center">
                <div className="rounded-lg bg-slate-50 p-2 dark:bg-slate-800/50">
                  <div className="text-[10px] text-slate-500">Spatial Coh.</div>
                  <div className="font-mono text-xs font-bold">
                    {formatMetricWithStd(
                      result.metrics.spatial_neighbor_coherence,
                      (result.n_runs ?? 1) > 1 ? result.metrics_std?.spatial_neighbor_coherence : null,
                      3
                    )}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-50 p-2 dark:bg-slate-800/50">
                  <div className="text-[10px] text-slate-500">Silhouette</div>
                  <div className="font-mono text-xs font-bold">
                    {formatMetricWithStd(
                      result.metrics.silhouette,
                      (result.n_runs ?? 1) > 1 ? result.metrics_std?.silhouette : null,
                      3
                    )}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-50 p-2 dark:bg-slate-800/50">
                  <div className="text-[10px] text-slate-500">NMI</div>
                  <div className="font-mono text-xs font-bold">
                    {formatMetricWithStd(
                      result.metrics.nmi,
                      (result.n_runs ?? 1) > 1 ? result.metrics_std?.nmi : null,
                      3
                    )}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-50 p-2 dark:bg-slate-800/50">
                  <div className="text-[10px] text-slate-500">ARI</div>
                  <div className="font-mono text-xs font-bold">
                    {formatMetricWithStd(
                      result.metrics.ari,
                      (result.n_runs ?? 1) > 1 ? result.metrics_std?.ari : null,
                      3
                    )}
                  </div>
                </div>
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200/90 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="mb-2 text-xs font-semibold text-slate-800 dark:text-slate-200">
                Learned View Contributions (α Weights)
              </div>
              <div className="space-y-1.5">
                {Object.entries(result.weights).map(([vName, weight]) => (
                  <div key={vName} className="flex items-center gap-2 text-xs">
                    <span className="w-16 font-mono text-[11px] font-semibold text-slate-700 dark:text-slate-300">
                      {vName}
                    </span>
                    <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-teal-600 to-blue-600"
                        style={{ width: `${Math.min(100, weight * 100)}%` }}
                      />
                    </div>
                    <span className="w-12 text-right font-mono text-[11px] text-slate-600 dark:text-slate-400">
                      {(weight * 100).toFixed(1)}%
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </main>

      {/* RIGHT PANEL: Biomedical Sample Inspector */}
      <div className="hidden w-80 shrink-0 border-l border-slate-200 bg-slate-50/70 p-3 xl:block dark:border-slate-800 dark:bg-slate-950/60">
        <SampleInspector
          datasetId={selectedDatasetId}
          spotId={selectedSpotId}
          assignedCluster={selectedColorIndex ?? selectedCluster}
          referenceLabel={selectedRefLabel}
          hasImage={Boolean(datasetDetail?.has_image)}
        />
      </div>
    </div>
  );
};
