import React from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Cpu,
  Database,
  FlaskConical,
  GitCompare,
  Layers,
  Microscope,
  ShieldAlert,
} from "lucide-react";
import { api } from "@/services/apiClient";
import { useAppStore } from "@/stores/useAppStore";
import { formatMetric } from "@/utils/colors";
import { LoadingSkeleton } from "@/components/LoadingSkeleton";

export const OverviewPage: React.FC = () => {
  const { setActiveSection, setSelectedDatasetId, setSelectedResultId } = useAppStore();

  const { data: datasets, isLoading: dsLoading } = useQuery({
    queryKey: ["datasets"],
    queryFn: api.listDatasets,
  });

  const { data: experiments, isLoading: expLoading } = useQuery({
    queryKey: ["experiments"],
    queryFn: api.listExperiments,
  });

  const totalSpots = datasets?.reduce((acc, d) => acc + d.n_spots, 0) ?? 0;

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
      {/* Hero / Project Abstract */}
      <section className="rounded-2xl border border-slate-200/90 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
          <div className="max-w-3xl space-y-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-teal-200 bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-800 dark:border-teal-900 dark:bg-teal-950/60 dark:text-teal-300">
              <FlaskConical className="h-3.5 w-3.5" />
              <span>DASFAA 2027 Research Demonstration · Spatial LMGEC</span>
            </div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl dark:text-white">
              Multi-View &amp; Multimodal Spatial Domain Clustering
            </h1>
            <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-300">
              Interactive biomedical research platform showcasing{" "}
              <strong className="font-semibold text-slate-900 dark:text-white">
                Linearly-Projected Multi-View Graph Embedding Clustering (LMGEC)
              </strong>
              . Combines sparse-filtered transcriptomics (RNA), surface proteomics (ADT), chromatin
              accessibility (ATAC), tissue microscopy patches, and spatially propagated graph views
              via alternating orthogonal projections and learned softmax view weights (α).
            </p>
          </div>
          <div className="flex shrink-0 flex-wrap gap-3">
            <button
              type="button"
              onClick={() => setActiveSection("workspace")}
              className="inline-flex items-center gap-2 rounded-xl bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-teal-800"
            >
              <span>Open Clustering Workspace</span>
              <ArrowRight className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => setActiveSection("comparison")}
              className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <GitCompare className="h-4 w-4" />
              <span>Compare Views</span>
            </button>
          </div>
        </div>

        {/* Key Statistics */}
        <div className="mt-6 grid grid-cols-2 gap-4 border-t border-slate-100 pt-5 sm:grid-cols-4 dark:border-slate-800">
          <div className="rounded-xl bg-slate-50 p-3.5 dark:bg-slate-800/50">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500 dark:text-slate-400">
              <Database className="h-4 w-4 text-teal-600" />
              <span>Benchmark Datasets</span>
            </div>
            <div className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">
              {datasets?.length ?? "—"}
            </div>
          </div>
          <div className="rounded-xl bg-slate-50 p-3.5 dark:bg-slate-800/50">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500 dark:text-slate-400">
              <Microscope className="h-4 w-4 text-blue-600" />
              <span>Total Tissue Spots</span>
            </div>
            <div className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">
              {totalSpots.toLocaleString()}
            </div>
          </div>
          <div className="rounded-xl bg-slate-50 p-3.5 dark:bg-slate-800/50">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500 dark:text-slate-400">
              <Layers className="h-4 w-4 text-violet-600" />
              <span>Supported Modalities</span>
            </div>
            <div className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">
              RNA · ADT · ATAC · H&amp;E
            </div>
          </div>
          <div className="rounded-xl bg-slate-50 p-3.5 dark:bg-slate-800/50">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500 dark:text-slate-400">
              <Cpu className="h-4 w-4 text-emerald-600" />
              <span>Precomputed Runs</span>
            </div>
            <div className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">
              {experiments?.length ?? "—"}
            </div>
          </div>
        </div>
      </section>

      {/* Datasets Grid */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-900 dark:text-white">
            Supported Biomedical Benchmarks
          </h2>
          <button
            type="button"
            onClick={() => setActiveSection("explorer")}
            className="text-xs font-semibold text-teal-700 hover:underline dark:text-teal-400"
          >
            Inspect in Dataset Explorer →
          </button>
        </div>
        {dsLoading ? (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            <LoadingSkeleton className="h-44" />
            <LoadingSkeleton className="h-44" />
            <LoadingSkeleton className="h-44" />
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {datasets?.map((ds) => (
              <div
                key={ds.id}
                className="flex flex-col justify-between rounded-2xl border border-slate-200/90 bg-white p-5 shadow-sm transition hover:border-teal-300 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-teal-700"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <span className="text-[11px] font-semibold uppercase tracking-wider text-teal-700 dark:text-teal-400">
                        {ds.tissue}
                      </span>
                      <h3 className="text-base font-semibold text-slate-900 dark:text-white">
                        {ds.title}
                      </h3>
                    </div>
                    <span className="rounded-lg bg-slate-100 px-2 py-0.5 font-mono text-xs font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                      K={ds.default_k}
                    </span>
                  </div>
                  <p className="mt-2 line-clamp-2 text-xs text-slate-600 dark:text-slate-400">
                    {ds.description}
                  </p>
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    <span className="rounded-md bg-blue-50 px-2 py-0.5 text-[11px] font-medium text-blue-700 dark:bg-blue-950/60 dark:text-blue-300">
                      {ds.n_spots.toLocaleString()} spots
                    </span>
                    <span className="rounded-md bg-teal-50 px-2 py-0.5 text-[11px] font-medium text-teal-700 dark:bg-teal-950/60 dark:text-teal-300">
                      RNA ({ds.n_rna_features.toLocaleString()})
                    </span>
                    {ds.extra_omics.map((ext) => (
                      <span
                        key={ext}
                        className="rounded-md bg-violet-50 px-2 py-0.5 text-[11px] font-medium uppercase text-violet-700 dark:bg-violet-950/60 dark:text-violet-300"
                      >
                        {ext}
                      </span>
                    ))}
                    {ds.has_image && (
                      <span className="rounded-md bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
                        Histology
                      </span>
                    )}
                  </div>
                </div>
                <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 dark:border-slate-800">
                  <span className="text-[11px] text-slate-500">
                    {ds.has_reference_labels
                      ? `${ds.n_reference_classes} reference classes`
                      : "Unsupervised (no ref. labels)"}
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedDatasetId(ds.id);
                      setSelectedResultId(null);
                      setActiveSection("workspace");
                    }}
                    className="text-xs font-semibold text-teal-700 hover:text-teal-800 dark:text-teal-400"
                  >
                    Explore →
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Precomputed Experiments */}
      <section className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-white">
              Saved &amp; Precomputed Experiments
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Real outputs exported from the PyTorch LMGEC pipeline. Click any run to inspect its spatial map and embeddings.
            </p>
          </div>
        </div>
        {expLoading ? (
          <LoadingSkeleton className="h-40" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                  <th className="pb-2 font-medium">Experiment</th>
                  <th className="pb-2 font-medium">Views</th>
                  <th className="pb-2 font-medium">K</th>
                  <th className="pb-2 font-medium">Silhouette</th>
                  <th className="pb-2 font-medium">Spatial Coh.</th>
                  <th className="pb-2 font-medium">NMI</th>
                  <th className="pb-2 font-medium">ARI</th>
                  <th className="pb-2 text-right font-medium">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                {experiments?.slice(0, 10).map((exp) => (
                  <tr key={exp.result_id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                    <td className="py-2.5 font-medium text-slate-900 dark:text-slate-100">
                      {exp.title}
                    </td>
                    <td className="py-2.5 font-mono text-[11px] text-slate-600 dark:text-slate-400">
                      {exp.views.join(", ")}
                    </td>
                    <td className="py-2.5 font-mono">{exp.k}</td>
                    <td className="py-2.5 font-mono">{formatMetric(exp.metrics.silhouette, 3)}</td>
                    <td className="py-2.5 font-mono">
                      {formatMetric(exp.metrics.spatial_neighbor_coherence, 3)}
                    </td>
                    <td className="py-2.5 font-mono">{formatMetric(exp.metrics.nmi, 3)}</td>
                    <td className="py-2.5 font-mono">{formatMetric(exp.metrics.ari, 3)}</td>
                    <td className="py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedDatasetId(exp.dataset_id);
                          setSelectedResultId(exp.result_id);
                          setActiveSection("workspace");
                        }}
                        className="rounded-lg bg-teal-50 px-2.5 py-1 text-[11px] font-semibold text-teal-700 hover:bg-teal-100 dark:bg-teal-950/60 dark:text-teal-300"
                      >
                        Load Run
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Research Prototype Notice */}
      <div className="flex items-start gap-3 rounded-xl border border-amber-200/80 bg-amber-50/70 p-4 text-xs text-amber-900 dark:border-amber-900/50 dark:bg-amber-950/30 dark:text-amber-200">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
        <div>
          <strong className="font-semibold">Academic Research Prototype:</strong> This application
          is designed for scientific exploration and benchmark demonstration at DASFAA 2027. It is
          not a medical device and is not intended for clinical diagnosis or patient care.
        </div>
      </div>
    </div>
  );
};
