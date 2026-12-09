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
 <section className="rounded-2xl border border-line bg-card p-6 shadow-sm ">
 <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
 <div className="max-w-3xl space-y-3">
 <div className="inline-flex items-center gap-2 rounded-full border border-accent bg-accent-soft px-3 py-1 text-xs font-semibold text-accent ">
 <FlaskConical className="h-3.5 w-3.5" />
 <span>DASFAA 2027 Research Demonstration · Spatial LMGEC</span>
 </div>
 <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl ">
 Multi-View &amp; Multimodal Spatial Domain Clustering
 </h1>
 <p className="text-sm leading-relaxed text-muted ">
 Interactive biomedical research platform showcasing{" "}
 <strong className="font-semibold text-ink ">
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
 className="inline-flex items-center gap-2 rounded-xl bg-accent text-accent-contrast px-4 py-2.5 text-sm font-semibold shadow-sm transition hover:bg-accent text-accent-contrast"
 >
 <span>Open Clustering Workspace</span>
 <ArrowRight className="h-4 w-4" />
 </button>
 <button
 type="button"
 onClick={() => setActiveSection("comparison")}
 className="inline-flex items-center gap-2 rounded-xl border border-line bg-card px-4 py-2.5 text-sm font-semibold text-ink transition hover:bg-subtle "
 >
 <GitCompare className="h-4 w-4" />
 <span>Compare Views</span>
 </button>
 </div>
 </div>

 {/* Key Statistics */}
 <div className="mt-6 grid grid-cols-2 gap-4 border-t border-line pt-5 sm:grid-cols-4 ">
 <div className="rounded-xl bg-subtle p-3.5 ">
 <div className="flex items-center gap-2 text-xs font-medium text-muted ">
 <Database className="h-4 w-4 text-accent" />
 <span>Benchmark Datasets</span>
 </div>
 <div className="mt-1 text-2xl font-bold text-ink ">
 {datasets?.length ?? "—"}
 </div>
 </div>
 <div className="rounded-xl bg-subtle p-3.5 ">
 <div className="flex items-center gap-2 text-xs font-medium text-muted ">
 <Microscope className="h-4 w-4 text-accent" />
 <span>Total Tissue Spots</span>
 </div>
 <div className="mt-1 text-2xl font-bold text-ink ">
 {totalSpots.toLocaleString()}
 </div>
 </div>
 <div className="rounded-xl bg-subtle p-3.5 ">
 <div className="flex items-center gap-2 text-xs font-medium text-muted ">
 <Layers className="h-4 w-4 text-secondary" />
 <span>Supported Modalities</span>
 </div>
 <div className="mt-1 text-2xl font-bold text-ink ">
 RNA · ADT · ATAC · H&amp;E
 </div>
 </div>
 <div className="rounded-xl bg-subtle p-3.5 ">
 <div className="flex items-center gap-2 text-xs font-medium text-muted ">
 <Cpu className="h-4 w-4 text-accent" />
 <span>Precomputed Runs</span>
 </div>
 <div className="mt-1 text-2xl font-bold text-ink ">
 {experiments?.length ?? "—"}
 </div>
 </div>
 </div>
 </section>

 {/* Datasets Grid */}
 <section className="space-y-3">
 <div className="flex items-center justify-between">
 <h2 className="text-base font-semibold text-ink ">
 Supported Biomedical Benchmarks
 </h2>
 <button
 type="button"
 onClick={() => setActiveSection("explorer")}
 className="text-xs font-semibold text-accent hover:underline "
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
 className="flex flex-col justify-between rounded-2xl border border-line bg-card p-5 shadow-sm transition hover:border-accent "
 >
 <div>
 <div className="flex items-start justify-between gap-2">
 <div>
 <span className="text-[11px] font-semibold uppercase tracking-wider text-accent ">
 {ds.tissue}
 </span>
 <h3 className="text-base font-semibold text-ink ">
 {ds.title}
 </h3>
 </div>
 <span className="rounded-lg bg-subtle px-2 py-0.5 font-mono text-xs font-medium text-ink ">
 K={ds.default_k}
 </span>
 </div>
 <p className="mt-2 line-clamp-2 text-xs text-muted ">
 {ds.description}
 </p>
 <div className="mt-3 flex flex-wrap gap-1.5">
 <span className="rounded-md bg-accent-soft px-2 py-0.5 text-[11px] font-medium text-accent ">
 {ds.n_spots.toLocaleString()} spots
 </span>
 <span className="rounded-md bg-accent-soft px-2 py-0.5 text-[11px] font-medium text-accent ">
 RNA ({ds.n_rna_features.toLocaleString()})
 </span>
 {ds.extra_omics.map((ext) => (
 <span
 key={ext}
 className="rounded-md bg-secondary-soft px-2 py-0.5 text-[11px] font-medium uppercase text-secondary "
 >
 {ext}
 </span>
 ))}
 {ds.has_image && (
 <span className="rounded-md bg-tertiary-soft px-2 py-0.5 text-[11px] font-medium text-tertiary ">
 Histology
 </span>
 )}
 </div>
 </div>
 <div className="mt-4 flex items-center justify-between border-t border-line pt-3 ">
 <span className="text-[11px] text-muted">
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
 className="text-xs font-semibold text-accent hover:text-accent "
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
 <section className="rounded-2xl border border-line bg-card p-5 shadow-sm ">
 <div className="mb-3 flex items-center justify-between">
 <div>
 <h2 className="text-base font-semibold text-ink ">
 Saved &amp; Precomputed Experiments
 </h2>
 <p className="text-xs text-muted ">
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
 <tr className="border-b border-line text-muted ">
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
 <tr key={exp.result_id} className="hover:bg-subtle ">
 <td className="py-2.5 font-medium text-ink ">
 {exp.title}
 </td>
 <td className="py-2.5 font-mono text-[11px] text-muted ">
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
 className="rounded-lg bg-accent-soft px-2.5 py-1 text-[11px] font-semibold text-accent hover:bg-accent-hover "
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
 <div className="flex items-start gap-3 rounded-xl border border-tertiary/40 bg-tertiary-soft p-4 text-xs text-tertiary ">
 <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-tertiary" />
 <div>
 <strong className="font-semibold">Academic Research Prototype:</strong> This application
 is designed for scientific exploration and benchmark demonstration at DASFAA 2027. It is
 not a medical device and is not intended for clinical diagnosis or patient care.
 </div>
 </div>
 </div>
 );
};
