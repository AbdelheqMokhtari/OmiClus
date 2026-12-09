import React, { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  Database,
  Info,
  Layers,
  Loader2,
  Plus,
  Save,
  Search,
  Trash2,
  Upload,
} from "lucide-react";
import type { Data, Layout } from "plotly.js";
import { api } from "@/services/apiClient";
import { useAppStore } from "@/stores/useAppStore";
import { getClusterColor } from "@/utils/colors";
import { PlotlyChart } from "@/components/PlotlyChart";
import { LoadingSkeleton } from "@/components/LoadingSkeleton";
import { SampleInspector } from "@/components/SampleInspector";

export const DatasetExplorerPage: React.FC = () => {
  const queryClient = useQueryClient();
  const {
    selectedDatasetId,
    setSelectedDatasetId,
    selectedSpotId,
    setSelectedSpotId,
    setActiveSection,
    theme,
  } = useAppStore();

  const [search, setSearch] = useState("");
  const [pageOffset, setPageOffset] = useState(0);
  const pageLimit = 50;

  // Custom Upload state
  const [showUpload, setShowUpload] = useState(false);
  const [uploadName, setUploadName] = useState("My_Tissue");
  const [exprFile, setExprFile] = useState<File | null>(null);
  const [coordsFile, setCoordsFile] = useState<File | null>(null);
  const [imgFile, setImgFile] = useState<File | null>(null);
  const [imgScale, setImgScale] = useState("1.0");
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  // Flexible View Builder state
  const [viewName, setViewName] = useState("RNA_pca");
  const [viewSource, setViewSource] = useState<"rna" | "adt" | "atac" | "image" | "graph">("rna");
  const [backbone, setBackbone] = useState<"resnet18" | "resnet50" | "vgg16">("resnet18");
  const [baseView, setBaseView] = useState<string>("");
  const [dimensions, setDimensions] = useState(32);
  const [maxFeatures, setMaxFeatures] = useState(2000);
  const [normalization, setNormalization] = useState<"auto" | "counts" | "none">("auto");
  const [patchRadius, setPatchRadius] = useState(32);
  const [reducePca, setReducePca] = useState(true);
  const [normalizeVector, setNormalizeVector] = useState(true);
  const [graphType, setGraphType] = useState<
    "knn" | "mutual_knn" | "radius" | "gaussian" | "delaunay" | "gabriel"
  >("knn");
  const [neighbors, setNeighbors] = useState(6);
  const [graphBeta, setGraphBeta] = useState(1.0);
  const [graphRadius, setGraphRadius] = useState("");
  const [viewBuilding, setViewBuilding] = useState(false);
  const [viewError, setViewError] = useState<string | null>(null);
  const [savingViews, setSavingViews] = useState(false);
  const [savingViewName, setSavingViewName] = useState<string | null>(null);

  const { data: datasets } = useQuery({
    queryKey: ["datasets"],
    queryFn: api.listDatasets,
  });

  const { data: detail, isLoading: detailLoading } = useQuery({
    queryKey: ["dataset-detail", selectedDatasetId],
    queryFn: () => api.getDatasetDetail(selectedDatasetId),
  });

  const { data: customViews, isLoading: viewsLoading } = useQuery({
    queryKey: ["custom-views", selectedDatasetId],
    queryFn: () => api.listCustomViews(selectedDatasetId),
  });

  const { data: samplesPage, isLoading: samplesLoading } = useQuery({
    queryKey: ["dataset-samples", selectedDatasetId, pageOffset, search],
    queryFn: () => api.listSamples(selectedDatasetId, pageOffset, pageLimit, search),
  });

  // Available raw sources for the selected dataset
  const availableSources = useMemo(() => {
    const opts: Array<{ value: "rna" | "adt" | "atac" | "image" | "graph"; label: string }> = [
      { value: "rna", label: "Gene Expression (RNA)" },
    ];
    if (detail?.extra_omics.includes("adt")) {
      opts.push({ value: "adt", label: "Surface Protein (ADT)" });
    }
    if (detail?.extra_omics.includes("atac")) {
      opts.push({ value: "atac", label: "Chromatin Accessibility (ATAC)" });
    }
    if (detail?.has_image) {
      opts.push({ value: "image", label: "Tissue Image (Vision Backbone)" });
    }
    opts.push({ value: "graph", label: "Spatial Graph (Coupled or X = I)" });
    return opts;
  }, [detail]);

  // Reference Domains Distribution bar chart
  const domainDistChart = useMemo(() => {
    const refPrev = detail?.reference_preview;
    if (!refPrev?.has_reference || !refPrev.domain_counts.length) return null;
    const isDark = theme === "dark";
    const data: Data[] = [
      {
        type: "bar",
        x: refPrev.domain_counts.map((d) => d.label),
        y: refPrev.domain_counts.map((d) => d.count),
        marker: {
          color: refPrev.domain_counts.map((_, idx) => getClusterColor(idx)),
        },
        hovertemplate: "Domain %{x}<br>Spots: %{y}<extra></extra>",
      },
    ];
    const layout: Partial<Layout> = {
      title: { text: "Reference Domains Distribution", font: { size: 13 } },
      margin: { t: 36, r: 16, b: 48, l: 48 },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      font: { color: isDark ? "#E2E8F0" : "#1E293B", size: 11 },
      xaxis: {
        type: "category",
        dtick: 1,
        title: "Reference Domain",
        gridcolor: isDark ? "#334155" : "#E2E8F0",
      },
      yaxis: { title: "Spots", gridcolor: isDark ? "#334155" : "#E2E8F0" },
    };
    return { data, layout };
  }, [detail, theme]);

  // Spatial Spots with Reference Domain Colors
  const refSpatialChart = useMemo(() => {
    const refPrev = detail?.reference_preview;
    if (!refPrev || !refPrev.spatial_coords.length) return null;
    const isDark = theme === "dark";
    const useImageCoords = Boolean(detail?.has_image && refPrev.image_coords);
    const coords = useImageCoords ? refPrev.image_coords! : refPrev.spatial_coords;
    const traces: Data[] = [];

    if (refPrev.has_reference && refPrev.domain_counts.length > 0) {
      refPrev.domain_counts.forEach((dom, domIdx) => {
        const xs: number[] = [];
        const ys: number[] = [];
        const customdata: string[] = [];
        const text: string[] = [];
        for (let i = 0; i < coords.length; i++) {
          if (refPrev.reference_labels[i] !== dom.label) continue;
          xs.push(coords[i][0]);
          ys.push(coords[i][1]);
          customdata.push(refPrev.spot_ids[i]);
          text.push(`Spot: ${refPrev.spot_ids[i]}<br>Reference: ${dom.label}`);
        }
        if (xs.length) {
          traces.push({
            type: "scattergl",
            mode: "markers",
            name: dom.label,
            x: xs,
            y: ys,
            customdata,
            text,
            hoverinfo: "text",
            marker: { color: getClusterColor(domIdx), size: 6, opacity: 0.85 },
          });
        }
      });
    } else {
      traces.push({
        type: "scattergl",
        mode: "markers",
        name: "Spots",
        x: coords.map((c) => c[0]),
        y: coords.map((c) => c[1]),
        customdata: refPrev.spot_ids,
        text: refPrev.spot_ids.map((sid) => `Spot: ${sid}`),
        hoverinfo: "text",
        marker: { color: "#0F766E", size: 5.5, opacity: 0.8 },
      });
    }

    const layout: Partial<Layout> = {
      title: {
        text: refPrev.has_reference
          ? "Spatial Spots · Reference Domain Colors"
          : "Spatial Spot Coordinates",
        font: { size: 13 },
      },
      margin: { t: 36, r: 16, b: 36, l: 42 },
      paper_bgcolor: "transparent",
      plot_bgcolor: isDark ? "#0F172A" : "#F8FAFC",
      font: { color: isDark ? "#E2E8F0" : "#0F172A", size: 11 },
      hovermode: "closest",
      showlegend: refPrev.has_reference && refPrev.domain_counts.length <= 16,
      legend: { orientation: "h", y: -0.15, font: { size: 10 } },
      xaxis: { title: "x", gridcolor: isDark ? "#1E293B" : "#E2E8F0", zeroline: false },
      yaxis: {
        title: "y",
        gridcolor: isDark ? "#1E293B" : "#E2E8F0",
        zeroline: false,
        autorange: "reversed",
        scaleanchor: "x",
      },
    };

    if (useImageCoords && detail?.image_dimensions) {
      const [w, h] = detail.image_dimensions;
      layout.images = [
        {
          source: api.getDatasetImageUrl(detail.id, "lowres"),
          xref: "x",
          yref: "y",
          x: 0,
          y: 0,
          sizex: w,
          sizey: h,
          sizing: "stretch",
          opacity: 0.45,
          layer: "below",
        },
      ];
    }

    return { data: traces, layout };
  }, [detail, theme]);

  const handleUploadDataset = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!exprFile || !coordsFile) return;
    setUploading(true);
    setUploadError(null);
    try {
      const fd = new FormData();
      fd.append("name", uploadName);
      fd.append("expression", exprFile);
      fd.append("coords", coordsFile);
      if (imgFile) fd.append("image", imgFile);
      fd.append("image_scale", imgScale || "1.0");
      const created = await api.uploadDataset(fd);
      await queryClient.invalidateQueries({ queryKey: ["datasets"] });
      setSelectedDatasetId(created.id);
      setShowUpload(false);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const handleCreateView = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!viewName.trim()) return;
    setViewBuilding(true);
    setViewError(null);
    try {
      await api.createCustomView(selectedDatasetId, {
        name: viewName.trim(),
        source: viewSource,
        backbone,
        base_view: viewSource === "graph" && baseView ? baseView : null,
        dimensions,
        max_features: maxFeatures,
        normalization,
        patch_radius: patchRadius,
        reduce_pca: reducePca,
        normalize_vector: normalizeVector,
        apply_graph: false,
        graph_type: graphType,
        neighbors,
        graph_radius: graphType === "radius" && graphRadius ? Number(graphRadius) : null,
        beta: graphBeta,
        seed: 0,
      });
      await queryClient.invalidateQueries({ queryKey: ["custom-views", selectedDatasetId] });
      // Suggest next convenient default name
      setViewName((prev) => (prev.endsWith("_2") ? prev : `${prev}_new`));
    } catch (err) {
      setViewError(err instanceof Error ? err.message : "Failed to construct view");
    } finally {
      setViewBuilding(false);
    }
  };

  const handleSaveViews = async () => {
    setSavingViews(true);
    try {
      await api.saveCustomViews(selectedDatasetId);
      await queryClient.invalidateQueries({ queryKey: ["custom-views", selectedDatasetId] });
    } finally {
      setSavingViews(false);
    }
  };

  const handleSaveSingleView = async (name: string) => {
    setSavingViewName(name);
    try {
      await api.saveCustomView(selectedDatasetId, name);
      await queryClient.invalidateQueries({ queryKey: ["custom-views", selectedDatasetId] });
    } finally {
      setSavingViewName(null);
    }
  };

  const handleDeleteView = async (name: string) => {
    await api.deleteCustomView(selectedDatasetId, name);
    await queryClient.invalidateQueries({ queryKey: ["custom-views", selectedDatasetId] });
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
      {/* Header + Dataset Picker + Upload Toggle */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200/90 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-teal-700 dark:text-teal-400">
            <Database className="h-3.5 w-3.5" />
            <span>Step 1 · Dataset Explorer &amp; View Preparation</span>
          </div>
          <h1 className="mt-1 text-xl font-bold text-slate-900 dark:text-white">
            {detail?.title ?? selectedDatasetId}
          </h1>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            {detail?.technology} · {detail?.paper_reference}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            aria-label="Select dataset"
            value={selectedDatasetId}
            onChange={(e) => {
              setSelectedDatasetId(e.target.value);
              setPageOffset(0);
              setViewSource("rna");
              setViewName("RNA_pca");
            }}
            className="rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-800 shadow-sm focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
          >
            {datasets?.map((d) => (
              <option key={d.id} value={d.id}>
                {d.title} ({d.n_spots.toLocaleString()} spots)
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => setShowUpload(!showUpload)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            <Upload className="h-3.5 w-3.5 text-teal-600" />
            <span>Upload Dataset</span>
          </button>
        </div>
      </div>

      {/* Custom Dataset Upload Panel */}
      {showUpload && (
        <form
          onSubmit={handleUploadDataset}
          className="rounded-2xl border border-teal-200 bg-teal-50/40 p-5 shadow-sm dark:border-teal-900/50 dark:bg-teal-950/20"
        >
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
            Upload Custom Dataset (.mat / .csv / .npy)
          </h2>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            Expression rows must match spatial coordinates (x, y) order.
          </p>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <div>
              <label className="text-[11px] font-medium text-slate-600 dark:text-slate-300">Dataset Name</label>
              <input
                type="text"
                required
                value={uploadName}
                onChange={(e) => setUploadName(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
              />
            </div>
            <div>
              <label className="text-[11px] font-medium text-slate-600 dark:text-slate-300">Expression *</label>
              <input
                type="file"
                required
                accept=".mat,.csv,.npy"
                onChange={(e) => setExprFile(e.target.files?.[0] ?? null)}
                className="mt-1 w-full text-[11px]"
              />
            </div>
            <div>
              <label className="text-[11px] font-medium text-slate-600 dark:text-slate-300">Coordinates *</label>
              <input
                type="file"
                required
                accept=".mat,.csv,.npy"
                onChange={(e) => setCoordsFile(e.target.files?.[0] ?? null)}
                className="mt-1 w-full text-[11px]"
              />
            </div>
            <div>
              <label className="text-[11px] font-medium text-slate-600 dark:text-slate-300">Tissue Image (opt)</label>
              <input
                type="file"
                accept=".png,.jpg,.jpeg,.tif,.tiff"
                onChange={(e) => setImgFile(e.target.files?.[0] ?? null)}
                className="mt-1 w-full text-[11px]"
              />
            </div>
            <div>
              <label className="text-[11px] font-medium text-slate-600 dark:text-slate-300">Image Scale</label>
              <input
                type="number"
                step="0.0001"
                value={imgScale}
                onChange={(e) => setImgScale(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-xs dark:border-slate-700 dark:bg-slate-800"
              />
            </div>
          </div>
          {uploadError && <p className="mt-2 text-xs text-red-600">{uploadError}</p>}
          <div className="mt-4 flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowUpload(false)}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium dark:border-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={uploading}
              className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-4 py-1.5 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
            >
              {uploading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              <span>{uploading ? "Uploading…" : "Load Dataset"}</span>
            </button>
          </div>
        </form>
      )}

      {detailLoading || !detail ? (
        <LoadingSkeleton className="h-72" />
      ) : (
        <>
          {/* Dataset Information Card */}
          <div className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
              <Info className="h-4 w-4 text-teal-600" />
              <span>Dataset Information</span>
            </div>
            <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">
              {detail.description}
            </p>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {detail.modalities.map((mod) => (
                <div
                  key={mod.key}
                  className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3 dark:border-slate-800 dark:bg-slate-800/40"
                >
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-teal-700 dark:text-teal-400">
                    {mod.kind}
                  </div>
                  <div className="mt-0.5 text-xs font-semibold text-slate-900 dark:text-white">
                    {mod.label}
                  </div>
                  <div className="mt-1 font-mono text-[11px] text-slate-600 dark:text-slate-300">
                    {mod.shape.join(" × ")}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Row 1: Tissue Microscopy Image + Spatial Spots w/ Reference Colors (2-column layout) */}
          <div className="grid gap-6 lg:grid-cols-2">
            <div className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <h2 className="mb-3 text-sm font-semibold text-slate-900 dark:text-white">
                Tissue Microscopy Image
              </h2>
              {detail.has_image ? (
                <img
                  src={api.getDatasetImageUrl(detail.id, "lowres")}
                  alt={`${detail.title} tissue`}
                  className="h-80 w-full rounded-xl border border-slate-200 bg-slate-100 object-contain dark:border-slate-800 dark:bg-slate-950"
                />
              ) : (
                <div className="flex h-80 items-center justify-center rounded-xl border border-dashed border-slate-200 p-4 text-center text-xs text-slate-500 dark:border-slate-800">
                  No histology image attached to this dataset.
                </div>
              )}
            </div>

            <div className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="h-88">
                {refSpatialChart ? (
                  <PlotlyChart
                    data={refSpatialChart.data}
                    layout={refSpatialChart.layout}
                    onPointClick={(pt) => {
                      if (typeof pt.customdata === "string") setSelectedSpotId(pt.customdata);
                    }}
                  />
                ) : (
                  <LoadingSkeleton className="h-full" />
                )}
              </div>
            </div>
          </div>

          {/* Row 2: Reference Domains Distribution */}
          {domainDistChart && (
            <div className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="h-64">
                <PlotlyChart data={domainDistChart.data} layout={domainDistChart.layout} />
              </div>
            </div>
          )}

          {/* Flexible View & Graph Preparation Builder */}
          <div className="grid gap-6 lg:grid-cols-5">
            <form
              onSubmit={handleCreateView}
              className="space-y-4 rounded-2xl border border-slate-200/90 bg-white p-5 shadow-sm lg:col-span-2 dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
                <Layers className="h-4 w-4 text-teal-600" />
                <span>Build Custom View</span>
              </div>

              <div className="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <label className="text-[11px] font-medium text-slate-500">Custom View Name</label>
                  <input
                    type="text"
                    required
                    value={viewName}
                    onChange={(e) => setViewName(e.target.value)}
                    placeholder="e.g. RNA_pca"
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-xs dark:border-slate-700 dark:bg-slate-800"
                  />
                </div>
                <div>
                  <label className="text-[11px] font-medium text-slate-500">Source Modality</label>
                  <select
                    value={viewSource}
                    onChange={(e) => {
                      const src = e.target.value as typeof viewSource;
                      setViewSource(src);
                      setViewName(
                        src === "image"
                          ? `Image_${backbone}`
                          : src === "graph"
                            ? "Spatial_Graph"
                            : `${src.toUpperCase()}_pca`
                      );
                    }}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
                  >
                    {availableSources.map((s) => (
                      <option key={s.value} value={s.value}>
                        {s.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {viewSource === "image" ? (
                <div className="space-y-2.5 rounded-xl border border-slate-200/80 bg-slate-50/70 p-3 text-xs dark:border-slate-800 dark:bg-slate-800/40">
                  <div>
                    <label className="text-[11px] font-medium text-slate-600 dark:text-slate-300">
                      Vision Backbone (without classification head)
                    </label>
                    <select
                      value={backbone}
                      onChange={(e) => {
                        const bb = e.target.value as typeof backbone;
                        setBackbone(bb);
                        setViewName(`Image_${bb}`);
                      }}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
                    >
                      <option value="resnet18">ResNet18 (512-D)</option>
                      <option value="resnet50">ResNet50 (2048-D)</option>
                      <option value="vgg16">VGG16 (4096-D)</option>
                    </select>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label className="text-[11px] text-slate-500">Spot Patch Radius (px)</label>
                      <input
                        type="number"
                        min={4}
                        max={256}
                        value={patchRadius}
                        onChange={(e) => setPatchRadius(Number(e.target.value))}
                        className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1 font-mono dark:border-slate-700 dark:bg-slate-800"
                      />
                    </div>
                    {reducePca && (
                      <div>
                        <label className="text-[11px] text-slate-500">PCA Dimensions</label>
                        <input
                          type="number"
                          min={2}
                          max={512}
                          value={dimensions}
                          onChange={(e) => setDimensions(Number(e.target.value))}
                          className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1 font-mono dark:border-slate-700 dark:bg-slate-800"
                        />
                      </div>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-4 pt-1">
                    <label className="flex items-center gap-1.5 text-[11px]">
                      <input
                        type="checkbox"
                        checked={reducePca}
                        onChange={(e) => setReducePca(e.target.checked)}
                        className="accent-teal-700"
                      />
                      <span>Reduce with PCA</span>
                    </label>
                    <label className="flex items-center gap-1.5 text-[11px]">
                      <input
                        type="checkbox"
                        checked={normalizeVector}
                        onChange={(e) => setNormalizeVector(e.target.checked)}
                        className="accent-teal-700"
                      />
                      <span>Normalize features</span>
                    </label>
                  </div>
                </div>
              ) : viewSource === "graph" ? (
                <div className="space-y-2.5 rounded-xl border border-slate-200/80 bg-slate-50/70 p-3 text-xs dark:border-slate-800 dark:bg-slate-800/40">
                  <div>
                    <label className="text-[11px] font-medium text-slate-600 dark:text-slate-300">
                      Couple with Feature View (or leave None for Graph-as-View, X = I)
                    </label>
                    <select
                      value={baseView}
                      onChange={(e) => setBaseView(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
                    >
                      <option value="">None — Graph as a View (X = I)</option>
                      {(customViews ?? []).map((cv) => (
                        <option key={cv.name} value={cv.name}>
                          Couple with: {cv.name} ({cv.n_features}D)
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label className="text-[11px] text-slate-500">Graph Type</label>
                      <select
                        value={graphType}
                        onChange={(e) => setGraphType(e.target.value as typeof graphType)}
                        className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-800"
                      >
                        <option value="knn">k-NN</option>
                        <option value="mutual_knn">Mutual k-NN</option>
                        <option value="gaussian">Gaussian / RBF</option>
                        <option value="radius">ε-ball / Radius</option>
                        <option value="delaunay">Delaunay</option>
                        <option value="gabriel">Gabriel</option>
                      </select>
                    </div>
                    <div>
                      <label className="text-[11px] text-slate-500">Neighbors</label>
                      <input
                        type="number"
                        min={1}
                        max={50}
                        value={neighbors}
                        onChange={(e) => setNeighbors(Number(e.target.value))}
                        className="mt-1 w-full rounded-lg border border-slate-200 px-2 py-1 font-mono dark:border-slate-700 dark:bg-slate-800"
                      />
                    </div>
                    <div title="Self-loop weight β in D^{-1/2}(A + βI)D^{-1/2}">
                      <label className="text-[11px] text-slate-500">Beta (self-loop β)</label>
                      <input
                        type="number"
                        step="0.1"
                        min={0}
                        value={graphBeta}
                        onChange={(e) => setGraphBeta(Number(e.target.value))}
                        className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1 font-mono dark:border-slate-700 dark:bg-slate-800"
                      />
                    </div>
                    {!baseView && (
                      <div>
                        <label className="text-[11px] text-slate-500">SVD Dimensions</label>
                        <input
                          type="number"
                          min={2}
                          max={256}
                          value={dimensions}
                          onChange={(e) => setDimensions(Number(e.target.value))}
                          className="mt-1 w-full rounded-lg border border-slate-200 px-2 py-1 font-mono dark:border-slate-700 dark:bg-slate-800"
                        />
                      </div>
                    )}
                    {graphType === "radius" && (
                      <div>
                        <label className="text-[11px] text-slate-500">Radius (optional)</label>
                        <input
                          type="number"
                          step="0.1"
                          value={graphRadius}
                          onChange={(e) => setGraphRadius(e.target.value)}
                          placeholder="Auto"
                          className="mt-1 w-full rounded-lg border border-slate-200 px-2 py-1 font-mono dark:border-slate-700 dark:bg-slate-800"
                        />
                      </div>
                    )}
                  </div>
                </div>
              ) : (
                <div className="space-y-2.5 text-xs">
                  <label className="flex items-center gap-1.5 text-[11px] font-medium text-slate-700 dark:text-slate-300">
                    <input
                      type="checkbox"
                      checked={reducePca}
                      onChange={(e) => setReducePca(e.target.checked)}
                      className="accent-teal-700"
                    />
                    <span>Reduce with PCA/SVD</span>
                  </label>
                  <div className="grid grid-cols-3 gap-2">
                    {reducePca && (
                      <div>
                        <label className="text-[11px] text-slate-500">PCA Dims</label>
                        <input
                          type="number"
                          min={2}
                          max={256}
                          value={dimensions}
                          onChange={(e) => setDimensions(Number(e.target.value))}
                          className="mt-1 w-full rounded-lg border border-slate-200 px-2 py-1.5 font-mono dark:border-slate-700 dark:bg-slate-800"
                        />
                      </div>
                    )}
                    <div title="Top N highest-variance genes or peaks kept before scaling">
                      <label className="text-[11px] text-slate-500">Top Var Features</label>
                      <input
                        type="number"
                        min={50}
                        max={50000}
                        step={1}
                        value={maxFeatures}
                        onChange={(e) => setMaxFeatures(Number(e.target.value))}
                        className="mt-1 w-full rounded-lg border border-slate-200 px-2 py-1.5 font-mono dark:border-slate-700 dark:bg-slate-800"
                      />
                    </div>
                    <div>
                      <label className="text-[11px] text-slate-500">Normalization</label>
                      <select
                        value={normalization}
                        onChange={(e) => setNormalization(e.target.value as typeof normalization)}
                        className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
                      >
                        <option value="auto">Auto</option>
                        <option value="counts">Counts</option>
                        <option value="none">None</option>
                      </select>
                    </div>
                  </div>
                </div>
              )}

              {viewError && (
                <div className="rounded-lg bg-red-50 p-2 text-xs text-red-700 dark:bg-red-950/40 dark:text-red-300">
                  {viewError}
                </div>
              )}

              <button
                type="submit"
                disabled={viewBuilding}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-teal-700 px-4 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-teal-800 disabled:opacity-60"
              >
                {viewBuilding ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span>
                      {viewSource === "image"
                        ? `Extracting ${backbone.toUpperCase()} patches…`
                        : "Constructing view…"}
                    </span>
                  </>
                ) : (
                  <>
                    <Plus className="h-4 w-4" />
                    <span>Generate View</span>
                  </>
                )}
              </button>
            </form>

            {/* Constructed Views Table + Save / Delete / Go to Workspace */}
            <div className="flex flex-col justify-between rounded-2xl border border-slate-200/90 bg-white p-5 shadow-sm lg:col-span-3 dark:border-slate-800 dark:bg-slate-900">
              <div>
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                      Constructed Views ({customViews?.length ?? 0})
                    </h2>
                    <p className="text-[11px] text-slate-500">
                      Save views to disk so you can reuse them immediately in the Workspace.
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={savingViews || !customViews?.length}
                      onClick={handleSaveViews}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                    >
                      {savingViews ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Save className="h-3.5 w-3.5 text-teal-600" />
                      )}
                      <span>Save All</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveSection("workspace")}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700"
                    >
                      <span>Go to Workspace</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>

                {viewsLoading ? (
                  <LoadingSkeleton className="h-44" />
                ) : !customViews?.length ? (
                  <div className="flex h-48 items-center justify-center rounded-xl border border-dashed border-slate-200 p-6 text-center text-xs text-slate-500 dark:border-slate-800">
                    No views constructed yet for this dataset. Use the builder on the left to generate your first view.
                  </div>
                ) : (
                  <div className="space-y-2.5">
                    {customViews.map((v) => (
                      <div
                        key={v.name}
                        className="flex items-center justify-between gap-3 rounded-xl border border-slate-200/80 bg-slate-50/70 p-3 dark:border-slate-800 dark:bg-slate-800/40"
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <span className="font-mono text-xs font-bold text-slate-900 dark:text-white">
                              {v.name}
                            </span>
                            <span className="rounded bg-teal-50 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-teal-700 dark:bg-teal-950/60 dark:text-teal-300">
                              {v.n_spots.toLocaleString()} × {v.n_features}
                            </span>
                            <span
                              className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                                v.saved_to_disk
                                  ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300"
                                  : "bg-amber-50 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300"
                              }`}
                            >
                              {v.saved_to_disk ? "Saved" : "In Memory"}
                            </span>
                          </div>
                          <div className="mt-1 truncate text-[11px] text-slate-500 dark:text-slate-400">
                            {v.description}
                          </div>
                        </div>
                        <div className="flex shrink-0 items-center gap-1">
                          {!v.saved_to_disk && (
                            <button
                              type="button"
                              disabled={savingViewName === v.name}
                              onClick={() => handleSaveSingleView(v.name)}
                              title={`Save ${v.name} to disk`}
                              className="inline-flex items-center gap-1 rounded-lg border border-teal-200 bg-white px-2 py-1 text-[11px] font-semibold text-teal-700 hover:bg-teal-50 disabled:opacity-50 dark:border-teal-800 dark:bg-slate-900 dark:text-teal-300"
                            >
                              {savingViewName === v.name ? (
                                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                              ) : (
                                <Save className="h-3.5 w-3.5" />
                              )}
                              <span>Save</span>
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => handleDeleteView(v.name)}
                            title={`Delete ${v.name}`}
                            className="rounded-lg p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950/40"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Paginated Spot Browser + Right Sample Inspector */}
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-sm lg:col-span-2 dark:border-slate-800 dark:bg-slate-900">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                  Spot Browser ({samplesPage?.total.toLocaleString() ?? 0} spots)
                </h2>
                <div className="relative">
                  <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
                  <input
                    type="text"
                    value={search}
                    onChange={(e) => {
                      setSearch(e.target.value);
                      setPageOffset(0);
                    }}
                    placeholder="Filter by spot ID..."
                    className="rounded-lg border border-slate-300 bg-white py-1.5 pl-8 pr-3 text-xs focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                  />
                </div>
              </div>

              {samplesLoading ? (
                <LoadingSkeleton className="h-64" />
              ) : (
                <>
                  <div className="max-h-80 overflow-y-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="sticky top-0 bg-white dark:bg-slate-900">
                        <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                          <th className="py-2 font-medium">Spot ID</th>
                          <th className="py-2 font-medium">Coords (x, y)</th>
                          <th className="py-2 font-medium">RNA Counts</th>
                          <th className="py-2 font-medium">Detected</th>
                          <th className="py-2 font-medium">Ref. Domain</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                        {samplesPage?.items.map((spot) => (
                          <tr
                            key={spot.spot_id}
                            onClick={() => setSelectedSpotId(spot.spot_id)}
                            className={`cursor-pointer transition hover:bg-teal-50/60 dark:hover:bg-teal-950/30 ${
                              selectedSpotId === spot.spot_id ? "bg-teal-50 dark:bg-teal-950/50" : ""
                            }`}
                          >
                            <td className="py-2 font-mono font-medium text-slate-900 dark:text-slate-100">
                              {spot.spot_id}
                            </td>
                            <td className="py-2 font-mono text-slate-500">
                              {spot.x.toFixed(1)}, {spot.y.toFixed(1)}
                            </td>
                            <td className="py-2 font-mono">{spot.total_counts?.toLocaleString() ?? "—"}</td>
                            <td className="py-2 font-mono">{spot.detected_genes?.toLocaleString() ?? "—"}</td>
                            <td className="py-2">{spot.reference_label ?? "—"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <div className="mt-3 flex items-center justify-between text-xs text-slate-500">
                    <span>
                      Showing {pageOffset + 1}–{Math.min(pageOffset + pageLimit, samplesPage?.total ?? 0)} of{" "}
                      {samplesPage?.total ?? 0}
                    </span>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={pageOffset === 0}
                        onClick={() => setPageOffset(Math.max(0, pageOffset - pageLimit))}
                        className="rounded-lg border border-slate-200 px-2.5 py-1 disabled:opacity-40 dark:border-slate-700"
                      >
                        Previous
                      </button>
                      <button
                        type="button"
                        disabled={pageOffset + pageLimit >= (samplesPage?.total ?? 0)}
                        onClick={() => setPageOffset(pageOffset + pageLimit)}
                        className="rounded-lg border border-slate-200 px-2.5 py-1 disabled:opacity-40 dark:border-slate-700"
                      >
                        Next
                      </button>
                    </div>
                  </div>
                </>
              )}
            </div>

            <SampleInspector
              datasetId={detail.id}
              spotId={selectedSpotId}
              assignedCluster={null}
              hasImage={detail.has_image}
            />
          </div>
        </>
      )}
    </div>
  );
};
