import React, { useEffect, useMemo, useState } from "react";
import { useQueries, useQuery } from "@tanstack/react-query";
import { GitCompare } from "lucide-react";
import type { Data, Layout } from "plotly.js";
import { api } from "@/services/apiClient";
import { useAppStore } from "@/stores/useAppStore";
import { formatMetric, getClusterColor } from "@/utils/colors";
import { PlotlyChart } from "@/components/PlotlyChart";
import { LoadingSkeleton } from "@/components/LoadingSkeleton";
import type { ClusteringResultResponse } from "@/types/api";

export const MultiViewComparisonPage: React.FC = () => {
  const { selectedDatasetId, setSelectedDatasetId, theme } = useAppStore();
  const [viewProjection, setViewProjection] = useState<"spatial" | "tsne">("spatial");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  const { data: datasets } = useQuery({
    queryKey: ["datasets"],
    queryFn: api.listDatasets,
  });

  const { data: experiments } = useQuery({
    queryKey: ["experiments"],
    queryFn: api.listExperiments,
  });

  const datasetExperiments = useMemo(
    () => experiments?.filter((e) => e.dataset_id === selectedDatasetId) ?? [],
    [experiments, selectedDatasetId]
  );

  // Auto-select up to 3 runs for side-by-side comparison
  useEffect(() => {
    if (!datasetExperiments.length) {
      setSelectedIds([]);
      return;
    }
    setSelectedIds(datasetExperiments.slice(0, 3).map((e) => e.result_id));
  }, [datasetExperiments]);

  const resultQueries = useQueries({
    queries: selectedIds.map((rid) => ({
      queryKey: ["clustering-result", rid],
      queryFn: () => api.getResult(rid),
    })),
  });

  const results = resultQueries
    .map((q) => q.data)
    .filter((r): r is ClusteringResultResponse => Boolean(r));

  const toggleRun = (rid: string) => {
    setSelectedIds((prev) =>
      prev.includes(rid)
        ? prev.length > 1
          ? prev.filter((id) => id !== rid)
          : prev
        : prev.length < 4
          ? [...prev, rid]
          : prev
    );
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200/90 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-teal-700 dark:text-teal-400">
            <GitCompare className="h-3.5 w-3.5" />
            <span>Multi-View Comparison</span>
          </div>
          <h1 className="mt-1 text-xl font-bold text-slate-900 dark:text-white">
            Single-View vs. Multimodal LMGEC Comparison
          </h1>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            Compare actual computed runs side-by-side across individual modalities, spatially propagated views, and fused multi-view representations.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex rounded-xl bg-slate-100 p-1 dark:bg-slate-800">
            {(["spatial", "tsne"] as const).map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => setViewProjection(mode)}
                className={`rounded-lg px-3 py-1 text-xs font-semibold ${
                  viewProjection === mode
                    ? "bg-white text-teal-700 shadow-sm dark:bg-slate-900 dark:text-teal-400"
                    : "text-slate-600 dark:text-slate-400"
                }`}
              >
                {mode === "spatial" ? "Spatial Map" : "t-SNE"}
              </button>
            ))}
          </div>
          <select
            value={selectedDatasetId}
            onChange={(e) => setSelectedDatasetId(e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-medium dark:border-slate-700 dark:bg-slate-800"
          >
            {datasets?.map((d) => (
              <option key={d.id} value={d.id}>
                {d.title}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Run Selector Chips */}
      <div className="rounded-2xl border border-slate-200/90 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-2 text-xs font-semibold text-slate-700 dark:text-slate-300">
          Select up to 4 configurations to compare:
        </div>
        <div className="flex flex-wrap gap-2">
          {datasetExperiments.map((exp) => {
            const active = selectedIds.includes(exp.result_id);
            return (
              <button
                key={exp.result_id}
                type="button"
                onClick={() => toggleRun(exp.result_id)}
                className={`rounded-xl border px-3 py-1.5 text-xs font-medium transition ${
                  active
                    ? "border-teal-600 bg-teal-50 text-teal-900 dark:border-teal-500 dark:bg-teal-950/50 dark:text-teal-200"
                    : "border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
                }`}
              >
                {exp.views.join(" + ")} (K={exp.k})
              </button>
            );
          })}
        </div>
      </div>

      {/* Side-by-Side Maps */}
      {resultQueries.some((q) => q.isLoading) ? (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          <LoadingSkeleton className="h-80" />
          <LoadingSkeleton className="h-80" />
          <LoadingSkeleton className="h-80" />
        </div>
      ) : (
        <div
          className={`grid gap-4 ${
            results.length === 1
              ? "grid-cols-1"
              : results.length === 2
                ? "md:grid-cols-2"
                : "md:grid-cols-2 lg:grid-cols-3"
          }`}
        >
          {results.map((res) => (
            <ComparisonCard key={res.result_id} result={res} mode={viewProjection} theme={theme} />
          ))}
        </div>
      )}

      {/* Metrics Comparison Table */}
      {results.length > 0 && (
        <div className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 text-sm font-semibold text-slate-900 dark:text-white">
            Quantitative Metrics &amp; Runtime Comparison
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                  <th className="pb-2 font-medium">Configuration</th>
                  <th className="pb-2 font-medium">Views</th>
                  <th className="pb-2 font-medium">Silhouette ↑</th>
                  <th className="pb-2 font-medium">Spatial Coh. ↑</th>
                  <th className="pb-2 font-medium">Davies-Bouldin ↓</th>
                  <th className="pb-2 font-medium">Calinski-H. ↑</th>
                  <th className="pb-2 font-medium">NMI ↑</th>
                  <th className="pb-2 font-medium">ARI ↑</th>
                  <th className="pb-2 font-medium">Runtime</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {results.map((res) => (
                  <tr key={res.result_id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                    <td className="py-2.5 font-semibold text-slate-900 dark:text-white">
                      {res.title.split("·").pop()?.trim() ?? res.result_id}
                    </td>
                    <td className="py-2.5 font-mono text-[11px]">{res.views.join(", ")}</td>
                    <td className="py-2.5 font-mono">{formatMetric(res.metrics.silhouette, 4)}</td>
                    <td className="py-2.5 font-mono">
                      {formatMetric(res.metrics.spatial_neighbor_coherence, 4)}
                    </td>
                    <td className="py-2.5 font-mono">{formatMetric(res.metrics.davies_bouldin, 4)}</td>
                    <td className="py-2.5 font-mono">
                      {formatMetric(res.metrics.calinski_harabasz, 1)}
                    </td>
                    <td className="py-2.5 font-mono">{formatMetric(res.metrics.nmi, 4)}</td>
                    <td className="py-2.5 font-mono">{formatMetric(res.metrics.ari, 4)}</td>
                    <td className="py-2.5 font-mono">
                      {res.elapsed_seconds !== null && res.elapsed_seconds !== undefined
                        ? `${res.elapsed_seconds.toFixed(2)}s`
                        : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};

const ComparisonCard: React.FC<{
  result: ClusteringResultResponse;
  mode: "spatial" | "tsne";
  theme: "light" | "dark";
}> = React.memo(({ result, mode, theme }) => {
  const { data, layout } = useMemo(() => {
    const isDark = theme === "dark";
    const coords =
      mode === "spatial" ? result.image_coords ?? result.spatial_coords : result.tsne_coords;
    const traces: Data[] = [];
    for (let c = 0; c < result.k; c++) {
      const xs: number[] = [];
      const ys: number[] = [];
      for (let i = 0; i < result.n_spots; i++) {
        if (result.labels[i] === c) {
          xs.push(coords[i][0]);
          ys.push(coords[i][1]);
        }
      }
      if (!xs.length) continue;
      traces.push({
        type: "scattergl",
        mode: "markers",
        name: `D${c + 1}`,
        x: xs,
        y: ys,
        marker: {
          color: getClusterColor(result.cluster_color_indices?.[c] ?? c),
          size: 5,
          opacity: 0.85,
        },
        hoverinfo: "skip",
      });
    }
    const lo: Partial<Layout> = {
      margin: { t: 10, r: 10, b: 24, l: 28 },
      paper_bgcolor: "transparent",
      plot_bgcolor: isDark ? "#0F172A" : "#F8FAFC",
      font: { color: isDark ? "#E2E8F0" : "#0F172A", size: 10 },
      showlegend: false,
      xaxis: { showticklabels: false, zeroline: false },
      yaxis: {
        showticklabels: false,
        zeroline: false,
        autorange: mode === "spatial" ? "reversed" : true,
        scaleanchor: mode === "spatial" ? "x" : undefined,
      },
    };
    return { data: traces, layout: lo };
  }, [result, mode, theme]);

  return (
    <div className="flex flex-col rounded-2xl border border-slate-200/90 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="mb-2 flex items-center justify-between gap-2">
        <span className="truncate text-xs font-semibold text-slate-900 dark:text-white">
          {result.views.join(" + ")}
        </span>
        <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] dark:bg-slate-800">
          K={result.k}
        </span>
      </div>
      <div className="h-64">
        <PlotlyChart data={data} layout={layout} />
      </div>
      <div className="mt-2 grid grid-cols-3 gap-1.5 border-t border-slate-100 pt-2 text-center text-[11px] dark:border-slate-800">
        <div>
          <span className="text-slate-400">Coh.</span>{" "}
          <span className="font-mono font-semibold">
            {formatMetric(result.metrics.spatial_neighbor_coherence, 3)}
          </span>
        </div>
        <div>
          <span className="text-slate-400">NMI</span>{" "}
          <span className="font-mono font-semibold">{formatMetric(result.metrics.nmi, 3)}</span>
        </div>
        <div>
          <span className="text-slate-400">ARI</span>{" "}
          <span className="font-mono font-semibold">{formatMetric(result.metrics.ari, 3)}</span>
        </div>
      </div>
    </div>
  );
});

ComparisonCard.displayName = "ComparisonCard";
