import React, { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BarChart3, Save, Trash2 } from "lucide-react";
import type { Data, Layout } from "plotly.js";
import { api } from "@/services/apiClient";
import { useAppStore } from "@/stores/useAppStore";
import { formatMetricWithStd, getChartTheme, getClusterColor } from "@/utils/colors";
import { PlotlyChart } from "@/components/PlotlyChart";
import { LoadingSkeleton } from "@/components/LoadingSkeleton";
import { SampleInspector } from "@/components/SampleInspector";

export const ClusterAnalysisPage: React.FC = () => {
  const queryClient = useQueryClient();
  const {
    selectedDatasetId,
    selectedResultId,
    setSelectedResultId,
    selectedSpotId,
    setSelectedSpotId,
    theme,
  } = useAppStore();

  const [compareMode, setCompareMode] = useState<"spatial" | "umap" | "tsne" | "pca">("spatial");
  const [saving, setSaving] = useState(false);

  const { data: experiments } = useQuery({
    queryKey: ["experiments"],
    queryFn: api.listExperiments,
  });

  const datasetExperiments = useMemo(
    () => experiments?.filter((e) => e.dataset_id === selectedDatasetId) ?? [],
    [experiments, selectedDatasetId]
  );

  const activeResultId = selectedResultId ?? datasetExperiments[0]?.result_id ?? experiments?.[0]?.result_id ?? null;

  const { data: result, isLoading } = useQuery({
    queryKey: ["clustering-result", activeResultId],
    queryFn: () => api.getResult(activeResultId!),
    enabled: Boolean(activeResultId),
  });

  const activeDatasetId = result?.dataset_id ?? selectedDatasetId;
  const { data: datasetDetail } = useQuery({
    queryKey: ["dataset-detail", activeDatasetId],
    queryFn: () => api.getDatasetDetail(activeDatasetId),
  });

  // Side-by-side Predicted vs Reference plots
  const sideBySidePlots = useMemo(() => {
    if (!result) return null;
    const ct = getChartTheme(theme);
    const useImageCoords =
      compareMode === "spatial" && Boolean(datasetDetail?.has_image) && Boolean(result.image_coords);
    const coords =
      compareMode === "spatial"
        ? useImageCoords
          ? result.image_coords!
          : result.spatial_coords
        : compareMode === "umap"
          ? (result.umap_coords?.length ? result.umap_coords : result.tsne_coords)
          : compareMode === "tsne"
            ? result.tsne_coords
            : result.pca_coords;

    const buildTraces = (kind: "predicted" | "reference"): Data[] => {
      const traces: Data[] = [];
      if (kind === "reference" && result.reference_labels) {
        const refClasses = Array.from(
          new Set(result.reference_labels.filter((x): x is string => Boolean(x)))
        ).sort((a, b) => (/^\d+$/.test(a) && /^\d+$/.test(b) ? Number(a) - Number(b) : a.localeCompare(b)));
        refClasses.forEach((refName, idx) => {
          const xs: number[] = [];
          const ys: number[] = [];
          const customdata: string[] = [];
          for (let i = 0; i < result.n_spots; i++) {
            if (result.reference_labels![i] !== refName) continue;
            xs.push(coords[i][0]);
            ys.push(coords[i][1]);
            customdata.push(result.spot_ids[i]);
          }
          if (xs.length) {
            traces.push({
              type: "scattergl",
              mode: "markers",
              name: `Ref ${refName}`,
              x: xs,
              y: ys,
              customdata,
              marker: { color: getClusterColor(idx, theme), size: 5.5, opacity: 0.85 },
            });
          }
        });
      } else {
        result.cluster_sizes.forEach(({ cluster: c }) => {
          const xs: number[] = [];
          const ys: number[] = [];
          const customdata: string[] = [];
          for (let i = 0; i < result.n_spots; i++) {
            if (result.labels[i] !== c) continue;
            xs.push(coords[i][0]);
            ys.push(coords[i][1]);
            customdata.push(result.spot_ids[i]);
          }
          if (xs.length) {
            traces.push({
              type: "scattergl",
              mode: "markers",
              name: `Domain ${c + 1}`,
              x: xs,
              y: ys,
              customdata,
              marker: {
                color: getClusterColor(result.cluster_color_indices?.[c] ?? c, theme),
                size: 5.5,
                opacity: 0.85,
              },
            });
          }
        });
      }
      return traces;
    };

    const makeLayout = (title: string): Partial<Layout> => {
      const lo: Partial<Layout> = {
        title: { text: title, font: { size: 12, color: ct.text } },
        margin: { t: 32, r: 12, b: 32, l: 38 },
        paper_bgcolor: "transparent",
        plot_bgcolor: ct.plotBg,
        font: { color: ct.text, size: 11 },
        hoverlabel: { bgcolor: ct.hoverBg, bordercolor: ct.hoverBorder, font: { color: ct.text } },
        hovermode: "closest",
        showlegend: false,
        xaxis: { zeroline: false, gridcolor: ct.grid, color: ct.secondaryText },
        yaxis: {
          zeroline: false,
          gridcolor: ct.grid,
          color: ct.secondaryText,
          autorange: compareMode === "spatial" ? "reversed" : true,
          scaleanchor: compareMode === "spatial" ? "x" : undefined,
        },
      };
      if (useImageCoords && datasetDetail?.image_dimensions) {
        const [w, h] = datasetDetail.image_dimensions;
        lo.images = [
          {
            source: api.getDatasetImageUrl(datasetDetail.id, "lowres"),
            xref: "x",
            yref: "y",
            x: 0,
            y: 0,
            sizex: w,
            sizey: h,
            sizing: "stretch",
            opacity: 0.35,
            layer: "below",
          },
        ];
      }
      return lo;
    };

    return {
      pred: { data: buildTraces("predicted"), layout: makeLayout("Predicted Domains") },
      ref: result.reference_labels_available
        ? { data: buildTraces("reference"), layout: makeLayout("Reference Domains") }
        : null,
    };
  }, [result, datasetDetail, compareMode, theme]);

  // Square Confusion Matrix (Predicted vs Reference)
  const confusionChart = useMemo(() => {
    if (!result?.reference_labels_available || !result.reference_labels) return null;
    const ct = getChartTheme(theme);
    const refClasses = Array.from(
      new Set(result.reference_labels.filter((x): x is string => Boolean(x)))
    ).sort((a, b) => (/^\d+$/.test(a) && /^\d+$/.test(b) ? Number(a) - Number(b) : a.localeCompare(b)));
    if (refClasses.length === 0) return null;

    const sortedClusters = [...result.cluster_sizes].sort((a, b) => a.cluster - b.cluster);
    const predLabels = sortedClusters.map((c) => `${c.cluster + 1}`);
    const z: number[][] = sortedClusters.map((c) => {
      const row = new Array<number>(refClasses.length).fill(0);
      for (let i = 0; i < result.n_spots; i++) {
        if (result.labels[i] === c.cluster && result.reference_labels![i]) {
          const j = refClasses.indexOf(result.reference_labels![i]!);
          if (j >= 0) row[j] += 1;
        }
      }
      return row;
    });

    const isSquare = sortedClusters.length === refClasses.length;
    const data: Data[] = [
      {
        type: "heatmap",
        z,
        x: refClasses,
        y: predLabels,
        colorscale: ct.heatmapScale,
        texttemplate: "%{z}",
        textfont: { size: 11 },
        hovertemplate: "Predicted %{y} vs Ref %{x}<br>Spots: %{z}<extra></extra>",
      } as Data,
    ];
    const layout: Partial<Layout> = {
      title: { text: "Confusion Matrix (Predicted vs. Reference)", font: { size: 13, color: ct.text } },
      margin: { t: 40, r: 24, b: 56, l: 64 },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      font: { color: ct.text, size: 11 },
      hoverlabel: { bgcolor: ct.hoverBg, bordercolor: ct.hoverBorder, font: { color: ct.text } },
      xaxis: {
        type: "category",
        dtick: 1,
        title: "Reference Domain",
        color: ct.secondaryText,
      },
      yaxis: {
        type: "category",
        dtick: 1,
        title: "Predicted Domain",
        color: ct.secondaryText,
        autorange: "reversed",
        scaleanchor: isSquare ? "x" : undefined,
        scaleratio: isSquare ? 1 : undefined,
      },
    };
    return { data, layout, isSquare };
  }, [result, theme]);

  // Cluster size distribution chart
  const sizeChart = useMemo(() => {
    if (!result) return null;
    const ct = getChartTheme(theme);
    const sorted = [...result.cluster_sizes].sort((a, b) => a.cluster - b.cluster);
    const data: Data[] = [
      {
        type: "bar",
        x: sorted.map((c) => `${c.cluster + 1}`),
        y: sorted.map((c) => c.count),
        marker: {
          color: sorted.map((c) => getClusterColor(result.cluster_color_indices?.[c.cluster] ?? c.cluster, theme)),
        },
        text: sorted.map((c) => `${c.percentage}%`),
        textposition: "auto",
      },
    ];
    const layout: Partial<Layout> = {
      title: { text: "Cluster Size Distribution", font: { size: 13, color: ct.text } },
      margin: { t: 38, r: 16, b: 44, l: 48 },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      font: { color: ct.text, size: 11 },
      hoverlabel: { bgcolor: ct.hoverBg, bordercolor: ct.hoverBorder, font: { color: ct.text } },
      xaxis: { type: "category", dtick: 1, title: "Predicted Domain", color: ct.secondaryText },
      yaxis: { title: "Spots", gridcolor: ct.grid, color: ct.secondaryText },
    };
    return { data, layout };
  }, [result, theme]);

  // Convergence loss curve
  const lossChart = useMemo(() => {
    if (!result?.logs?.length) return null;
    const ct = getChartTheme(theme);
    const data: Data[] = [
      {
        type: "scatter",
        mode: "lines+markers",
        x: result.logs.map((l) => l.iteration),
        y: result.logs.map((l) => l.loss),
        line: { color: ct.accent, width: 2 },
        marker: { size: 5 },
      },
    ];
    const layout: Partial<Layout> = {
      title: { text: "LMGEC Objective Loss Convergence", font: { size: 13, color: ct.text } },
      margin: { t: 38, r: 16, b: 40, l: 56 },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      font: { color: ct.text, size: 11 },
      hoverlabel: { bgcolor: ct.hoverBg, bordercolor: ct.hoverBorder, font: { color: ct.text } },
      xaxis: { title: "Iteration", gridcolor: ct.grid, color: ct.secondaryText },
      yaxis: { title: "Weighted Loss", gridcolor: ct.grid, color: ct.secondaryText },
    };
    return { data, layout };
  }, [result, theme]);

  const clusterRepresentatives = useMemo(() => {
    if (!result) return [];
    return result.cluster_sizes.map((item) => {
      const members: number[] = [];
      for (let i = 0; i < result.n_spots; i++) {
        if (result.labels[i] === item.cluster) members.push(i);
      }
      return { ...item, sampleSpotIds: members.slice(0, 4).map((idx) => result.spot_ids[idx]) };
    });
  }, [result]);

  const selectedSpotIndex = result && selectedSpotId ? result.spot_ids.indexOf(selectedSpotId) : -1;
  const selectedCluster = selectedSpotIndex >= 0 && result ? result.labels[selectedSpotIndex] : null;
  const selectedColorIndex =
    selectedCluster !== null && result
      ? (result.cluster_color_indices?.[selectedCluster] ?? selectedCluster)
      : null;
  const selectedRef =
    selectedSpotIndex >= 0 && result?.reference_labels ? result.reference_labels[selectedSpotIndex] : null;

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
      {/* Header + Experiment Selector + Save/Delete */}
      <div className="flex flex-wrap items-center justify-between gap-4 sci-card p-5">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-accent">
            <BarChart3 className="h-3.5 w-3.5" />
            <span>Cluster Analysis</span>
          </div>
          <h1 className="mt-1 text-xl font-bold text-ink">
            {result?.title ?? "No Experiment Selected"}
          </h1>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(experiments?.length ?? 0) > 0 && (
            <select
              value={activeResultId ?? ""}
              onChange={(e) => setSelectedResultId(e.target.value)}
              className="rounded-xl border border-line bg-card px-3 py-2 text-xs font-medium "
            >
              {experiments?.map((exp) => (
                <option key={exp.result_id} value={exp.result_id}>
                  {exp.saved_to_disk ? "[Saved] " : "[Session] "}
                  {exp.title} (K={exp.k})
                </option>
              ))}
            </select>
          )}
          {result && (
            <>
              <button
                type="button"
                disabled={saving || result.saved_to_disk}
                onClick={async () => {
                  setSaving(true);
                  try {
                    const saved = await api.saveExperiment(result.result_id);
                    queryClient.setQueryData(["clustering-result", result.result_id], saved);
                    await queryClient.invalidateQueries({ queryKey: ["experiments"] });
                  } finally {
                    setSaving(false);
                  }
                }}
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-semibold ${
                  result.saved_to_disk
                    ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300"
                    : "border-accent/40 bg-accent-soft text-accent hover:bg-accent/20"
                }`}
              >
                <Save className="h-3.5 w-3.5" />
                <span>{result.saved_to_disk ? "Saved" : saving ? "Saving…" : "Save Experiment"}</span>
              </button>
              <button
                type="button"
                onClick={async () => {
                  await api.deleteExperiment(result.result_id);
                  setSelectedResultId(null);
                  await queryClient.invalidateQueries({ queryKey: ["experiments"] });
                }}
                title="Delete experiment"
                className="rounded-xl border border-line p-2 text-muted hover:bg-red-50 hover:text-red-600 dark:border-slate-700 dark:hover:bg-red-950/40"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </>
          )}
        </div>
      </div>

      {isLoading ? (
        <LoadingSkeleton className="h-72" />
      ) : !result ? (
        <div className="rounded-2xl border border-dashed border-line bg-card p-12 text-center text-sm text-muted ">
          Run an experiment in the <strong>Workspace</strong> first to analyze its clusters, confusion matrix, and side-by-side spatial comparison here.
        </div>
      ) : (
        <>
          {/* Metrics Strip */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-8">
            {[
              [
                "Spatial Coh.",
                formatMetricWithStd(
                  result.metrics.spatial_neighbor_coherence,
                  (result.n_runs ?? 1) > 1 ? result.metrics_std?.spatial_neighbor_coherence : null,
                  3
                ),
              ],
              [
                "Silhouette",
                formatMetricWithStd(
                  result.metrics.silhouette,
                  (result.n_runs ?? 1) > 1 ? result.metrics_std?.silhouette : null,
                  3
                ),
              ],
              [
                "Davies-B.",
                formatMetricWithStd(
                  result.metrics.davies_bouldin,
                  (result.n_runs ?? 1) > 1 ? result.metrics_std?.davies_bouldin : null,
                  3
                ),
              ],
              [
                "Calinski-H.",
                formatMetricWithStd(
                  result.metrics.calinski_harabasz,
                  (result.n_runs ?? 1) > 1 ? result.metrics_std?.calinski_harabasz : null,
                  1
                ),
              ],
              [
                "NMI",
                formatMetricWithStd(
                  result.metrics.nmi,
                  (result.n_runs ?? 1) > 1 ? result.metrics_std?.nmi : null,
                  3
                ),
              ],
              [
                "ARI",
                formatMetricWithStd(
                  result.metrics.ari,
                  (result.n_runs ?? 1) > 1 ? result.metrics_std?.ari : null,
                  3
                ),
              ],
              [
                "F1 Macro",
                formatMetricWithStd(
                  result.metrics.f1_macro_matched,
                  (result.n_runs ?? 1) > 1 ? result.metrics_std?.f1_macro_matched : null,
                  3
                ),
              ],
              ["Runtime", result.elapsed_seconds ? `${result.elapsed_seconds.toFixed(2)}s` : "—"],
            ].map(([label, val]) => (
              <div
                key={label}
                className="rounded-xl border sci-card p-3 text-center"
              >
                <div className="text-[10px] font-medium uppercase text-muted">{label}</div>
                <div className="mt-0.5 font-mono text-sm font-bold text-ink">
                  {val}
                </div>
              </div>
            ))}
          </div>

          {/* Side-by-Side Predicted vs Reference Comparison */}
          {sideBySidePlots && (
            <div className="sci-card p-4">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-ink">
                  Predicted vs. Reference Comparison
                </h2>
                <div className="flex items-center gap-1 rounded-xl bg-subtle p-1 dark:bg-slate-800">
                  {(["spatial", "umap", "tsne", "pca"] as const).map((m) => (
                    <button
                      key={m}
                      type="button"
                      onClick={() => setCompareMode(m)}
                      className={`rounded-lg px-2.5 py-1 text-xs font-semibold ${
                        compareMode === m
                          ? "bg-white text-teal-700 shadow-sm dark:bg-slate-900 dark:text-teal-400"
                          : "text-muted"
                      }`}
                    >
                      {m === "spatial" ? "Spatial" : m.toUpperCase()}
                    </button>
                  ))}
                </div>
              </div>
              <div className={`grid gap-4 ${sideBySidePlots.ref ? "lg:grid-cols-2" : "grid-cols-1"}`}>
                <div className="h-80">
                  <PlotlyChart
                    data={sideBySidePlots.pred.data}
                    layout={sideBySidePlots.pred.layout}
                    onPointClick={(pt) => {
                      if (typeof pt.customdata === "string") setSelectedSpotId(pt.customdata);
                    }}
                  />
                </div>
                {sideBySidePlots.ref && (
                  <div className="h-80">
                    <PlotlyChart
                      data={sideBySidePlots.ref.data}
                      layout={sideBySidePlots.ref.layout}
                      onPointClick={(pt) => {
                        if (typeof pt.customdata === "string") setSelectedSpotId(pt.customdata);
                      }}
                    />
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Confusion Matrix + Cluster Size Distribution */}
          <div className={`grid gap-6 ${confusionChart ? "lg:grid-cols-2" : "grid-cols-1"}`}>
            {confusionChart && (
              <div className="flex items-center justify-center sci-card p-4">
                <div className={confusionChart.isSquare ? "aspect-square w-full max-w-[460px]" : "h-96 w-full"}>
                  <PlotlyChart data={confusionChart.data} layout={confusionChart.layout} />
                </div>
              </div>
            )}
            <div className="h-96 sci-card p-4">
              {sizeChart && <PlotlyChart data={sizeChart.data} layout={sizeChart.layout} />}
            </div>
          </div>

          {/* Convergence Loss */}
          {lossChart && (
            <div className="h-64 sci-card p-4">
              <PlotlyChart data={lossChart.data} layout={lossChart.layout} />
            </div>
          )}

          {/* Discovered Domains Table + Right Sample Inspector */}
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="rounded-2xl border border-line/90 bg-white p-5 shadow-sm lg:col-span-2 ">
              <h2 className="mb-3 text-sm font-semibold text-ink">
                Discovered Domains &amp; Representative Spots
              </h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-line text-muted ">
                      <th className="pb-2 font-medium">Domain</th>
                      <th className="pb-2 font-medium">Spots</th>
                      <th className="pb-2 font-medium">Share</th>
                      <th className="pb-2 font-medium">Sample Spot IDs (click to inspect)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {clusterRepresentatives.map((row) => (
                      <tr key={row.cluster}>
                        <td className="py-2.5">
                          <span
                            className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold text-white"
                            style={{
                              backgroundColor: getClusterColor(
                                result.cluster_color_indices?.[row.cluster] ?? row.cluster,
                                theme
                              ),
                              color: theme === "dark" ? "#151C1E" : "#FFFFFF",
                            }}
                          >
                            Domain {row.cluster + 1}
                          </span>
                        </td>
                        <td className="py-2.5 font-mono">{row.count.toLocaleString()}</td>
                        <td className="py-2.5 font-mono">{row.percentage.toFixed(1)}%</td>
                        <td className="py-2.5">
                          <div className="flex flex-wrap gap-1.5">
                            {row.sampleSpotIds.map((sid) => (
                              <button
                                key={sid}
                                type="button"
                                onClick={() => setSelectedSpotId(sid)}
                                className={`rounded border px-1.5 py-0.5 font-mono text-[10px] transition ${
                                  selectedSpotId === sid
                                    ? "border-teal-600 bg-teal-50 text-teal-800 dark:bg-teal-950/50 dark:text-teal-300"
                                    : "border-line bg-subtle/60 text-slate-700 hover:bg-subtle  dark:text-slate-300"
                                }`}
                              >
                                {sid}
                              </button>
                            ))}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <SampleInspector
              datasetId={result.dataset_id}
              spotId={selectedSpotId}
              assignedCluster={selectedColorIndex ?? selectedCluster}
              referenceLabel={selectedRef}
              hasImage={Boolean(datasetDetail?.has_image)}
            />
          </div>
        </>
      )}
    </div>
  );
};
