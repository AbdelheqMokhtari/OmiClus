import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Crosshair, Dna, Layers, Microscope, Tag } from "lucide-react";
import { api } from "@/services/apiClient";
import { getClusterColor } from "@/utils/colors";
import { LoadingSkeleton } from "./LoadingSkeleton";

interface SampleInspectorProps {
  datasetId: string;
  spotId: string | null;
  assignedCluster: number | null;
  referenceLabel?: string | null;
  hasImage: boolean;
}

export const SampleInspector: React.FC<SampleInspectorProps> = React.memo(
  ({ datasetId, spotId, assignedCluster, referenceLabel, hasImage }) => {
    const { data, isLoading, isError, error } = useQuery({
      queryKey: ["sample-detail", datasetId, spotId],
      queryFn: () => api.getSampleDetail(datasetId, spotId!),
      enabled: Boolean(datasetId && spotId),
      staleTime: 5 * 60 * 1000,
    });

    if (!spotId) {
      return (
        <aside className="flex h-full flex-col items-center justify-center rounded-2xl border border-slate-200/80 bg-white p-6 text-center shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex h-12 w-12 items-center justify-center rounded-full bg-teal-50 text-teal-700 dark:bg-teal-950/60 dark:text-teal-300">
            <Crosshair className="h-6 w-6" />
          </div>
          <h3 className="mt-4 text-sm font-semibold text-slate-900 dark:text-slate-100">
            Biomedical Sample Inspector
          </h3>
          <p className="mt-1.5 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
            Click any spot in the spatial tissue map or 2D embedding to inspect its molecular profile, coordinates, and histology patch.
          </p>
        </aside>
      );
    }

    const clusterColor = assignedCluster !== null ? getClusterColor(assignedCluster) : "#64748B";

    return (
      <aside className="flex h-full flex-col gap-4 overflow-y-auto rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-start justify-between gap-2 border-b border-slate-100 pb-3 dark:border-slate-800">
          <div className="min-w-0">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-teal-700 dark:text-teal-400">
              Spot Inspector
            </span>
            <h3 className="truncate font-mono text-sm font-semibold text-slate-900 dark:text-slate-100" title={spotId}>
              {spotId}
            </h3>
          </div>
          {assignedCluster !== null && (
            <span
              className="inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold text-white"
              style={{ backgroundColor: clusterColor }}
            >
              Domain {assignedCluster + 1}
            </span>
          )}
        </div>

        {/* Reference Label vs Predicted Cluster distinction */}
        <div className="grid grid-cols-2 gap-2 text-xs">
          <div className="rounded-xl border border-slate-200/70 bg-slate-50/70 p-2.5 dark:border-slate-800 dark:bg-slate-800/40">
            <div className="flex items-center gap-1 text-[11px] font-medium text-slate-500 dark:text-slate-400">
              <Layers className="h-3.5 w-3.5 text-teal-600" />
              <span>Predicted</span>
            </div>
            <div className="mt-1 font-semibold text-slate-900 dark:text-slate-100">
              {assignedCluster !== null ? `Cluster ${assignedCluster + 1}` : "Unclustered"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200/70 bg-slate-50/70 p-2.5 dark:border-slate-800 dark:bg-slate-800/40">
            <div className="flex items-center gap-1 text-[11px] font-medium text-slate-500 dark:text-slate-400">
              <Tag className="h-3.5 w-3.5 text-violet-600" />
              <span>Reference</span>
            </div>
            <div className="mt-1 font-semibold text-slate-900 dark:text-slate-100">
              {referenceLabel || data?.reference_label || "Not annotated"}
            </div>
          </div>
        </div>

        {isLoading && <LoadingSkeleton className="h-52 w-full" />}
        {isError && (
          <div className="rounded-xl bg-amber-50 p-3 text-xs text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
            Could not load spot details:{" "}
            {error instanceof Error ? error.message : "Backend request failed"}
          </div>
        )}

        {data && (
          <>
            {/* Histology patch crop (available in live backend mode) */}
            {hasImage && data.image_patch_url && (
              <div className="rounded-xl border border-slate-200/80 p-2.5 dark:border-slate-800">
                <div className="mb-2 flex items-center justify-between text-xs font-medium text-slate-700 dark:text-slate-300">
                  <span className="flex items-center gap-1.5">
                    <Microscope className="h-3.5 w-3.5 text-teal-600" />
                    Histology Spot Patch
                  </span>
                  <span className="font-mono text-[11px] text-slate-400">
                    ({data.image_x?.toFixed(0)}, {data.image_y?.toFixed(0)}) px
                  </span>
                </div>
                <img
                  src={data.image_patch_url}
                  alt={`Histology patch for ${spotId}`}
                  className="h-36 w-full rounded-lg border border-slate-200 object-cover dark:border-slate-700"
                />
              </div>
            )}

            {/* Spatial coordinates & RNA summary */}
            <div className="grid grid-cols-3 gap-2 text-center">
              <div className="rounded-lg bg-slate-50 p-2 dark:bg-slate-800/50">
                <div className="text-[10px] uppercase text-slate-500">Coords</div>
                <div className="mt-0.5 font-mono text-xs font-semibold text-slate-800 dark:text-slate-200">
                  {data.x.toFixed(1)}, {data.y.toFixed(1)}
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 p-2 dark:bg-slate-800/50">
                <div className="text-[10px] uppercase text-slate-500">RNA Sum</div>
                <div className="mt-0.5 font-mono text-xs font-semibold text-slate-800 dark:text-slate-200">
                  {data.summary_stats.total_rna_counts?.toLocaleString() ?? "—"}
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 p-2 dark:bg-slate-800/50">
                <div className="text-[10px] uppercase text-slate-500">Detected</div>
                <div className="mt-0.5 font-mono text-xs font-semibold text-slate-800 dark:text-slate-200">
                  {data.summary_stats.detected_genes?.toLocaleString() ?? "—"}
                </div>
              </div>
            </div>

            {/* Top RNA Features */}
            <div>
              <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-800 dark:text-slate-200">
                <Dna className="h-3.5 w-3.5 text-blue-600" />
                <span>Top Expressed RNA Features</span>
              </div>
              <div className="space-y-1.5">
                {data.top_rna_features.slice(0, 8).map((item) => {
                  const maxVal = data.top_rna_features[0]?.value || 1;
                  const pct = Math.min(100, Math.max(4, (item.value / maxVal) * 100));
                  return (
                    <div key={item.feature} className="text-xs">
                      <div className="flex justify-between text-[11px]">
                        <span className="truncate font-mono text-slate-700 dark:text-slate-300">
                          {item.feature}
                        </span>
                        <span className="font-mono text-slate-500">{item.value.toFixed(2)}</span>
                      </div>
                      <div className="mt-0.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                        <div
                          className="h-full rounded-full bg-teal-600 dark:bg-teal-500"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Extra Omics Profiles (ADT / ATAC) */}
            {Object.entries(data.extra_omics_profiles).map(([modality, entries]) => (
              <div key={modality}>
                <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-800 dark:text-slate-200">
                  <span className="h-2 w-2 rounded-full bg-violet-600" />
                  <span>Top {modality} Features</span>
                </div>
                <div className="space-y-1.5">
                  {entries.slice(0, 6).map((item) => {
                    const maxVal = entries[0]?.value || 1;
                    const pct = Math.min(100, Math.max(4, (item.value / Math.max(maxVal, 1e-6)) * 100));
                    return (
                      <div key={item.feature} className="text-xs">
                        <div className="flex justify-between text-[11px]">
                          <span className="truncate font-mono text-slate-700 dark:text-slate-300">
                            {item.feature}
                          </span>
                          <span className="font-mono text-slate-500">{item.value.toFixed(2)}</span>
                        </div>
                        <div className="mt-0.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                          <div
                            className="h-full rounded-full bg-violet-600 dark:bg-violet-500"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </>
        )}
      </aside>
    );
  }
);

SampleInspector.displayName = "SampleInspector";
