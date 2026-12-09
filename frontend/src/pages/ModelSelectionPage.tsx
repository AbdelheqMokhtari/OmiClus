import React, { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Award, FlaskConical, Loader2, Sliders, Sparkles } from "lucide-react";
import type { Data, Layout } from "plotly.js";
import { api } from "@/services/apiClient";
import { useAppStore } from "@/stores/useAppStore";
import { PlotlyChart } from "@/components/PlotlyChart";

export const ModelSelectionPage: React.FC = () => {
  const {
    selectedDatasetId,
    setSelectedDatasetId,
    setTunedParams,
    setActiveSection,
    theme,
  } = useAppStore();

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

  const availableViews = useMemo(() => (customViews ?? []).map((v) => v.name), [customViews]);
  const [selectedViews, setSelectedViews] = useState<string[]>([]);

  // K-Sweep (Elbow + Silhouette/Reference) state
  const [minK, setMinK] = useState(2);
  const [maxK, setMaxK] = useState(14);
  const [elbowLoading, setElbowLoading] = useState(false);
  const [elbowResult, setElbowResult] = useState<{
    ks: number[];
    inertias: number[];
    silhouettes: Array<number | null>;
    spatial_coherences: Array<number | null>;
    nmis: Array<number | null>;
    aris: Array<number | null>;
    has_reference: boolean;
  } | null>(null);

  // Optuna (Fixed K or Flexible K) state
  const [searchK, setSearchK] = useState(false);
  const [fixedK, setFixedK] = useState(10);
  const [optMinK, setOptMinK] = useState(2);
  const [optMaxK, setOptMaxK] = useState(16);
  const [optunaMetric, setOptunaMetric] = useState<
    "silhouette" | "spatial_neighbor_coherence" | "calinski_harabasz" | "davies_bouldin"
  >("silhouette");
  const [nTrials, setNTrials] = useState(8);
  const [optunaLoading, setOptunaLoading] = useState(false);
  const [optunaResult, setOptunaResult] = useState<{
    k: number;
    search_k: boolean;
    metric: string;
    best_value: number;
    best_params: Record<string, number>;
    n_trials: number;
    trials: Array<{ trial: number; value: number; params: Record<string, number> }>;
  } | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    setSelectedViews(availableViews);
  }, [availableViews]);

  useEffect(() => {
    if (datasetDetail) {
      setFixedK(datasetDetail.default_k);
      setElbowResult(null);
      setOptunaResult(null);
    }
  }, [datasetDetail]);

  const handleToggleView = (name: string) => {
    setSelectedViews((prev) =>
      prev.includes(name) ? (prev.length > 1 ? prev.filter((v) => v !== name) : prev) : [...prev, name]
    );
  };

  const handleRunElbow = async () => {
    setElbowLoading(true);
    setErrorMsg(null);
    try {
      const data = await api.runElbow({
        dataset_id: selectedDatasetId,
        selected_views: selectedViews.length ? selectedViews : undefined,
        dimensions: 32,
        max_features: 2000,
        normalization: "auto",
        seed: 0,
        min_k: minK,
        max_k: maxK,
      });
      setElbowResult(data);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "K-sweep failed");
    } finally {
      setElbowLoading(false);
    }
  };

  const handleRunOptuna = async () => {
    setOptunaLoading(true);
    setErrorMsg(null);
    try {
      const data = await api.runOptuna({
        dataset_id: selectedDatasetId,
        k: fixedK,
        search_k: searchK,
        min_k: optMinK,
        max_k: optMaxK,
        selected_views: selectedViews.length ? selectedViews : undefined,
        selection: selectedViews.join(",") || "molecular",
        metric: optunaMetric,
        n_trials: nTrials,
        dimensions: 32,
        max_features: 2000,
        graph_type: "knn",
        normalization: "auto",
        patch_radius: 32,
        seed: 0,
      });
      setOptunaResult(data);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Optuna search failed");
    } finally {
      setOptunaLoading(false);
    }
  };

  // Peak recommendations from K-Sweep
  const kRecommendations = useMemo(() => {
    if (!elbowResult) return null;
    let bestSilIdx = -1;
    let bestCohIdx = -1;
    elbowResult.silhouettes.forEach((v, idx) => {
      if (v !== null && (bestSilIdx === -1 || v > (elbowResult.silhouettes[bestSilIdx] ?? -Infinity))) {
        bestSilIdx = idx;
      }
    });
    elbowResult.spatial_coherences.forEach((v, idx) => {
      if (v !== null && (bestCohIdx === -1 || v > (elbowResult.spatial_coherences[bestCohIdx] ?? -Infinity))) {
        bestCohIdx = idx;
      }
    });
    return {
      bestSilK: bestSilIdx >= 0 ? elbowResult.ks[bestSilIdx] : null,
      bestSilVal: bestSilIdx >= 0 ? elbowResult.silhouettes[bestSilIdx] : null,
      bestCohK: bestCohIdx >= 0 ? elbowResult.ks[bestCohIdx] : null,
      bestCohVal: bestCohIdx >= 0 ? elbowResult.spatial_coherences[bestCohIdx] : null,
    };
  }, [elbowResult]);

  // Elbow Inertia Chart
  const elbowChart = useMemo(() => {
    if (!elbowResult) return null;
    const isDark = theme === "dark";
    const data: Data[] = [
      {
        type: "scatter",
        mode: "lines+markers",
        name: "Inertia",
        x: elbowResult.ks,
        y: elbowResult.inertias,
        fill: "tozeroy",
        fillcolor: "rgba(15, 118, 110, 0.08)",
        line: { color: "#0F766E", width: 2.5 },
        marker: { size: 7 },
      },
    ];
    const layout: Partial<Layout> = {
      title: { text: "Elbow Method · Within-Cluster Inertia", font: { size: 13 } },
      margin: { t: 38, r: 16, b: 42, l: 56 },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      font: { color: isDark ? "#E2E8F0" : "#0F172A", size: 11 },
      xaxis: { title: "K (Domains)", dtick: 1, gridcolor: isDark ? "#334155" : "#E2E8F0" },
      yaxis: { title: "Inertia", gridcolor: isDark ? "#334155" : "#E2E8F0" },
    };
    return { data, layout };
  }, [elbowResult, theme]);

  // Silhouette & Reference Metrics vs K Chart
  const qualityChart = useMemo(() => {
    if (!elbowResult) return null;
    const isDark = theme === "dark";
    const data: Data[] = [
      {
        type: "scatter",
        mode: "lines+markers",
        name: "Silhouette",
        x: elbowResult.ks,
        y: elbowResult.silhouettes,
        line: { color: "#2563EB", width: 2.5 },
        marker: { size: 6 },
      },
      {
        type: "scatter",
        mode: "lines+markers",
        name: "Spatial Coherence",
        x: elbowResult.ks,
        y: elbowResult.spatial_coherences,
        line: { color: "#0F766E", width: 2 },
        marker: { size: 6 },
      },
    ];
    if (elbowResult.has_reference) {
      data.push(
        {
          type: "scatter",
          mode: "lines+markers",
          name: "NMI (Ref)",
          x: elbowResult.ks,
          y: elbowResult.nmis,
          line: { color: "#7C3AED", width: 2, dash: "dot" },
          marker: { size: 6 },
        },
        {
          type: "scatter",
          mode: "lines+markers",
          name: "ARI (Ref)",
          x: elbowResult.ks,
          y: elbowResult.aris,
          line: { color: "#D97706", width: 2, dash: "dash" },
          marker: { size: 6 },
        }
      );
    }
    const layout: Partial<Layout> = {
      title: { text: "Cluster Quality & Reference Alignment vs. K", font: { size: 13 } },
      margin: { t: 38, r: 16, b: 42, l: 48 },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      font: { color: isDark ? "#E2E8F0" : "#0F172A", size: 11 },
      legend: { orientation: "h", y: -0.22, font: { size: 10 } },
      xaxis: { title: "K (Domains)", dtick: 1, gridcolor: isDark ? "#334155" : "#E2E8F0" },
      yaxis: { title: "Score", gridcolor: isDark ? "#334155" : "#E2E8F0" },
    };
    return { data, layout };
  }, [elbowResult, theme]);

  // Optuna Trials Chart (with running-best envelope)
  const optunaChart = useMemo(() => {
    if (!optunaResult?.trials?.length) return null;
    const isDark = theme === "dark";
    const minimize = optunaResult.metric === "davies_bouldin";
    const runningBest: number[] = [];
    let current = minimize ? Infinity : -Infinity;
    for (const t of optunaResult.trials) {
      current = minimize ? Math.min(current, t.value) : Math.max(current, t.value);
      runningBest.push(current);
    }

    const data: Data[] = [
      {
        type: "scatter",
        mode: "markers",
        name: "Trial",
        x: optunaResult.trials.map((t) => t.trial),
        y: optunaResult.trials.map((t) => t.value),
        marker: { size: 8, color: "#7C3AED" },
        text: optunaResult.trials.map(
          (t) =>
            `Trial ${t.trial}<br>K=${t.params.k ?? optunaResult.k}, T=${t.params.temperature?.toFixed(2)}, p=${t.params.embedding_dim}, iter=${t.params.max_iter}`
        ),
        hoverinfo: "y+text",
      },
      {
        type: "scatter",
        mode: "lines",
        name: "Best So Far",
        x: optunaResult.trials.map((t) => t.trial),
        y: runningBest,
        line: { color: "#0F766E", width: 2, dash: "dot" },
      },
    ];
    const layout: Partial<Layout> = {
      title: {
        text: optunaResult.search_k
          ? `Optuna Optimization History (Flexible K, Best K=${optunaResult.k})`
          : `Optuna Optimization History (Fixed K=${optunaResult.k})`,
        font: { size: 13 },
      },
      margin: { t: 38, r: 16, b: 40, l: 52 },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      font: { color: isDark ? "#E2E8F0" : "#0F172A", size: 11 },
      legend: { orientation: "h", y: -0.22, font: { size: 10 } },
      xaxis: { title: "Trial", dtick: 1, gridcolor: isDark ? "#334155" : "#E2E8F0" },
      yaxis: { title: optunaResult.metric, gridcolor: isDark ? "#334155" : "#E2E8F0" },
    };
    return { data, layout };
  }, [optunaResult, theme]);

  const sortedTrials = useMemo(() => {
    if (!optunaResult?.trials?.length) return [];
    const minimize = optunaResult.metric === "davies_bouldin";
    return [...optunaResult.trials].sort((a, b) => (minimize ? a.value - b.value : b.value - a.value));
  }, [optunaResult]);

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
      {/* Header + Dataset & Views Context */}
      <div className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-violet-700 dark:text-violet-400">
              <FlaskConical className="h-3.5 w-3.5" />
              <span>Model Selection · K-Finding &amp; Optuna Search</span>
            </div>
            <h1 className="mt-1 text-xl font-bold text-slate-900 dark:text-white">
              Choose K &amp; Optimize LMGEC Hyperparameters
            </h1>
          </div>

          <select
            value={selectedDatasetId}
            onChange={(e) => setSelectedDatasetId(e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium dark:border-slate-700 dark:bg-slate-800"
          >
            {datasets?.map((d) => (
              <option key={d.id} value={d.id}>
                {d.title} ({d.n_spots.toLocaleString()} spots)
              </option>
            ))}
          </select>
        </div>

        {/* Active Views selector */}
        <div className="mt-4 border-t border-slate-100 pt-3 dark:border-slate-800">
          <div className="mb-2 flex items-center justify-between text-xs font-medium text-slate-600 dark:text-slate-400">
            <span>
              Active Views for K-Sweep &amp; Optuna{" "}
              {availableViews.length === 0 && "(No saved/created views yet — using default RNA view)"}
            </span>
            {availableViews.length > 0 && (
              <span className="font-mono text-[11px] text-teal-700 dark:text-teal-400">
                {selectedViews.length}/{availableViews.length} selected
              </span>
            )}
          </div>
          {availableViews.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {availableViews.map((v) => {
                const checked = selectedViews.includes(v);
                return (
                  <label
                    key={v}
                    className={`flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1 font-mono text-xs transition ${
                      checked
                        ? "border-teal-600 bg-teal-50 text-teal-900 dark:border-teal-500 dark:bg-teal-950/40 dark:text-teal-200"
                        : "border-slate-200 bg-white text-slate-600 dark:border-slate-700 dark:bg-slate-800"
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => handleToggleView(v)}
                      className="accent-teal-700"
                    />
                    <span>{v}</span>
                  </label>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {errorMsg && (
        <div className="rounded-xl bg-red-50 p-3 text-xs text-red-700 dark:bg-red-950/40 dark:text-red-300">
          {errorMsg}
        </div>
      )}

      {/* SECTION 1: K-Finding (Elbow + Silhouette + Reference Metrics) */}
      <section className="space-y-4 rounded-2xl border border-slate-200/90 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-white">
              1. Find Number of Domains (K)
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Sweep K across your selected views to compare Elbow inertia, Silhouette, Spatial Coherence, and Reference NMI/ARI.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-4 text-xs">
            <label className="flex items-center gap-2">
              <span className="text-slate-500">Min K: {minK}</span>
              <input
                type="range"
                min={2}
                max={15}
                value={minK}
                onChange={(e) => setMinK(Math.min(Number(e.target.value), maxK - 1))}
                className="w-20 accent-teal-700"
              />
            </label>
            <label className="flex items-center gap-2">
              <span className="text-slate-500">Max K: {maxK}</span>
              <input
                type="range"
                min={3}
                max={25}
                value={maxK}
                onChange={(e) => setMaxK(Math.max(Number(e.target.value), minK + 1))}
                className="w-20 accent-teal-700"
              />
            </label>
            <button
              type="button"
              disabled={elbowLoading}
              onClick={handleRunElbow}
              className="inline-flex items-center gap-1.5 rounded-xl bg-teal-700 px-4 py-2 font-semibold text-white shadow-sm hover:bg-teal-800 disabled:opacity-60"
            >
              {elbowLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
              <span>{elbowLoading ? "Running K-Sweep…" : "Run K-Sweep"}</span>
            </button>
          </div>
        </div>

        {elbowResult && elbowChart && qualityChart && (
          <>
            {kRecommendations && (
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="flex items-center justify-between rounded-xl border border-blue-200 bg-blue-50/60 px-4 py-2.5 text-xs dark:border-blue-900/50 dark:bg-blue-950/30">
                  <span className="font-medium text-blue-900 dark:text-blue-200">
                    Peak Silhouette Score
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      if (kRecommendations.bestSilK) {
                        setSearchK(false);
                        setFixedK(kRecommendations.bestSilK);
                      }
                    }}
                    className="rounded-lg bg-blue-600 px-2.5 py-1 font-mono font-semibold text-white hover:bg-blue-700"
                  >
                    K={kRecommendations.bestSilK} ({kRecommendations.bestSilVal?.toFixed(3)})
                  </button>
                </div>
                <div className="flex items-center justify-between rounded-xl border border-teal-200 bg-teal-50/60 px-4 py-2.5 text-xs dark:border-teal-900/50 dark:bg-teal-950/30">
                  <span className="font-medium text-teal-900 dark:text-teal-200">
                    Peak Spatial Coherence
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      if (kRecommendations.bestCohK) {
                        setSearchK(false);
                        setFixedK(kRecommendations.bestCohK);
                      }
                    }}
                    className="rounded-lg bg-teal-700 px-2.5 py-1 font-mono font-semibold text-white hover:bg-teal-800"
                  >
                    K={kRecommendations.bestCohK} ({kRecommendations.bestCohVal?.toFixed(3)})
                  </button>
                </div>
              </div>
            )}

            <div className="grid gap-6 lg:grid-cols-2">
              <div className="h-72">
                <PlotlyChart data={elbowChart.data} layout={elbowChart.layout} />
              </div>
              <div className="h-72">
                <PlotlyChart data={qualityChart.data} layout={qualityChart.layout} />
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3 text-xs dark:border-slate-800">
              <span className="font-medium text-slate-600 dark:text-slate-400">
                Click any K to send to Optuna / Workspace:
              </span>
              {elbowResult.ks.map((kVal) => (
                <button
                  key={kVal}
                  type="button"
                  onClick={() => {
                    setSearchK(false);
                    setFixedK(kVal);
                  }}
                  className={`rounded-lg px-2.5 py-1 font-mono text-xs font-semibold transition ${
                    !searchK && fixedK === kVal
                      ? "bg-teal-700 text-white"
                      : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
                  }`}
                >
                  K={kVal}
                </button>
              ))}
            </div>
          </>
        )}
      </section>

      {/* SECTION 2: Optuna Search (Fixed K or Flexible K) */}
      <section className="space-y-4 rounded-2xl border border-slate-200/90 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-white">
              2. Optuna LMGEC Hyperparameter Search
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Optimize Temperature, Embedding Dim (p), and Max Iterations with Fixed K or Flexible K range.
            </p>
          </div>

          <div className="flex items-center gap-1 rounded-xl bg-slate-100 p-1 text-xs dark:bg-slate-800">
            <button
              type="button"
              onClick={() => setSearchK(false)}
              className={`rounded-lg px-3 py-1 font-semibold transition ${
                !searchK
                  ? "bg-white text-violet-700 shadow-sm dark:bg-slate-900 dark:text-violet-300"
                  : "text-slate-600 dark:text-slate-400"
              }`}
            >
              Fixed K
            </button>
            <button
              type="button"
              onClick={() => setSearchK(true)}
              className={`rounded-lg px-3 py-1 font-semibold transition ${
                searchK
                  ? "bg-white text-violet-700 shadow-sm dark:bg-slate-900 dark:text-violet-300"
                  : "text-slate-600 dark:text-slate-400"
              }`}
            >
              Flexible K
            </button>
          </div>
        </div>

        {/* Optuna Controls Strip */}
        <div className="grid gap-4 rounded-xl border border-slate-200/80 bg-slate-50/70 p-4 text-xs sm:grid-cols-2 lg:grid-cols-4 dark:border-slate-800 dark:bg-slate-800/40">
          {!searchK ? (
            <div>
              <div className="flex justify-between font-medium">
                <span className="text-slate-600 dark:text-slate-300">Fixed K</span>
                <span className="font-mono font-bold text-violet-700 dark:text-violet-300">{fixedK}</span>
              </div>
              <input
                type="range"
                min={2}
                max={25}
                value={fixedK}
                onChange={(e) => setFixedK(Number(e.target.value))}
                className="mt-2 w-full accent-violet-600"
              />
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-[11px] text-slate-500">Min K</label>
                <input
                  type="number"
                  min={2}
                  max={40}
                  value={optMinK}
                  onChange={(e) => setOptMinK(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 font-mono dark:border-slate-700 dark:bg-slate-900"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-500">Max K</label>
                <input
                  type="number"
                  min={3}
                  max={50}
                  value={optMaxK}
                  onChange={(e) => setOptMaxK(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 font-mono dark:border-slate-700 dark:bg-slate-900"
                />
              </div>
            </div>
          )}

          <div>
            <label className="text-[11px] font-medium text-slate-600 dark:text-slate-300">
              Optimization Objective
            </label>
            <select
              value={optunaMetric}
              onChange={(e) => setOptunaMetric(e.target.value as typeof optunaMetric)}
              className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
            >
              <option value="silhouette">Silhouette (maximize)</option>
              <option value="spatial_neighbor_coherence">Spatial Coherence (maximize)</option>
              <option value="calinski_harabasz">Calinski-Harabasz (maximize)</option>
              <option value="davies_bouldin">Davies-Bouldin (minimize)</option>
            </select>
          </div>

          <div>
            <div className="flex justify-between font-medium">
              <span className="text-slate-600 dark:text-slate-300">Optuna Trials</span>
              <span className="font-mono font-bold text-violet-700 dark:text-violet-300">{nTrials}</span>
            </div>
            <input
              type="range"
              min={3}
              max={25}
              value={nTrials}
              onChange={(e) => setNTrials(Number(e.target.value))}
              className="mt-2 w-full accent-violet-600"
            />
          </div>

          <div className="flex items-end">
            <button
              type="button"
              disabled={optunaLoading}
              onClick={handleRunOptuna}
              className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-violet-600 px-4 py-2.5 font-semibold text-white shadow-sm hover:bg-violet-700 disabled:opacity-60"
            >
              {optunaLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sliders className="h-4 w-4" />}
              <span>{optunaLoading ? `Running (${nTrials} trials)…` : "Run Optuna Search"}</span>
            </button>
          </div>
        </div>

        {optunaResult && optunaChart && (
          <div className="space-y-4">
            <div className="grid gap-6 lg:grid-cols-3">
              <div className="h-72 lg:col-span-2">
                <PlotlyChart data={optunaChart.data} layout={optunaChart.layout} />
              </div>
              <div className="flex flex-col justify-between rounded-xl border border-violet-200 bg-violet-50/60 p-4 dark:border-violet-900/50 dark:bg-violet-950/30">
                <div className="space-y-2.5">
                  <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-violet-700 dark:text-violet-300">
                    <Award className="h-4 w-4" />
                    <span>Best LMGEC Configuration</span>
                  </div>
                  <div className="text-lg font-bold text-slate-900 dark:text-white">
                    {optunaResult.metric}: {optunaResult.best_value.toFixed(4)}
                  </div>
                  <dl className="space-y-1.5 font-mono text-xs text-slate-700 dark:text-slate-300">
                    <div className="flex justify-between">
                      <dt>Domains (K):</dt>
                      <dd className="font-semibold">{optunaResult.k}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt>Temperature:</dt>
                      <dd className="font-semibold">{optunaResult.best_params.temperature?.toFixed(3)}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt>Embedding Dim (p):</dt>
                      <dd className="font-semibold">{optunaResult.best_params.embedding_dim}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt>Max Iterations:</dt>
                      <dd className="font-semibold">{optunaResult.best_params.max_iter}</dd>
                    </div>
                  </dl>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setTunedParams({
                      k: optunaResult.k,
                      temperature: Number(optunaResult.best_params.temperature?.toFixed(3)),
                      embeddingDim: optunaResult.best_params.embedding_dim,
                      maxIter: optunaResult.best_params.max_iter,
                    });
                    setActiveSection("workspace");
                  }}
                  className="mt-4 inline-flex w-full items-center justify-center gap-1.5 rounded-xl bg-violet-700 px-3 py-2 text-xs font-semibold text-white hover:bg-violet-800"
                >
                  <span>Apply to Workspace</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            {/* Trials Leaderboard */}
            {sortedTrials.length > 0 && (
              <div className="overflow-x-auto rounded-xl border border-slate-200/80 p-3 dark:border-slate-800">
                <div className="mb-2 text-xs font-semibold text-slate-700 dark:text-slate-300">
                  Top Optuna Trials
                </div>
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                      <th className="pb-1.5 font-medium">Trial</th>
                      <th className="pb-1.5 font-medium">{optunaResult.metric}</th>
                      <th className="pb-1.5 font-medium">K</th>
                      <th className="pb-1.5 font-medium">Temperature</th>
                      <th className="pb-1.5 font-medium">Embedding Dim (p)</th>
                      <th className="pb-1.5 font-medium">Max Iter</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-mono dark:divide-slate-800">
                    {sortedTrials.slice(0, 8).map((t, idx) => (
                      <tr key={t.trial} className={idx === 0 ? "bg-violet-50/50 dark:bg-violet-950/20" : ""}>
                        <td className="py-1.5">#{t.trial}</td>
                        <td className="py-1.5 font-semibold">{t.value.toFixed(4)}</td>
                        <td className="py-1.5">{t.params.k ?? optunaResult.k}</td>
                        <td className="py-1.5">{t.params.temperature?.toFixed(3)}</td>
                        <td className="py-1.5">{t.params.embedding_dim}</td>
                        <td className="py-1.5">{t.params.max_iter}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
};
