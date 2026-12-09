import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Crosshair, Dna, Layers, Microscope, Tag } from "lucide-react";
import { api } from "@/services/apiClient";
import { useAppStore } from "@/stores/useAppStore";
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
    const theme = useAppStore((s) => s.theme);
    const { data, isLoading, isError, error } = useQuery({
      queryKey: ["sample-detail", datasetId, spotId],
      queryFn: () => api.getSampleDetail(datasetId, spotId!),
      enabled: Boolean(datasetId && spotId),
      staleTime: 5 * 60 * 1000,
    });

    if (!spotId) {
      return (
        <aside className="sci-card flex h-full flex-col items-center justify-center p-6 text-center">
          <div className="flex h-11 w-11 items-center justify-center rounded-full bg-accent-soft text-accent">
            <Crosshair className="h-5 w-5" />
          </div>
          <h3 className="mt-4 text-sm font-medium text-ink">Biomedical Sample Inspector</h3>
          <p className="mt-1.5 text-xs leading-relaxed text-muted">
            Click any spot in the spatial tissue map or embedding to inspect its molecular profile,
            coordinates, and histology patch.
          </p>
        </aside>
      );
    }

    const clusterColor =
      assignedCluster !== null ? getClusterColor(assignedCluster, theme) : "var(--text-secondary)";

    return (
      <aside className="sci-card flex h-full flex-col gap-4 overflow-y-auto p-4">
        <div className="flex items-start justify-between gap-2 border-b border-line pb-3">
          <div className="min-w-0">
            <span className="text-[11px] font-medium uppercase tracking-wider text-accent">
              Spot Inspector
            </span>
            <h3 className="truncate font-mono text-sm font-semibold text-ink" title={spotId}>
              {spotId}
            </h3>
          </div>
          {assignedCluster !== null && (
            <span
              className="inline-flex shrink-0 items-center rounded-full px-2.5 py-0.5 text-xs font-semibold text-white"
              style={{
                backgroundColor: clusterColor,
                color: theme === "dark" ? "#151C1E" : "#FFFFFF",
              }}
            >
              Domain {assignedCluster + 1}
            </span>
          )}
        </div>

        {/* Reference Label vs Predicted Cluster distinction */}
        <div className="grid grid-cols-2 gap-2 text-xs">
          <div className="rounded-lg border border-line bg-subtle/60 p-2.5">
            <div className="flex items-center gap-1 text-[11px] font-medium text-muted">
              <Layers className="h-3.5 w-3.5 text-accent" />
              <span>Predicted</span>
            </div>
            <div className="mt-1 font-medium text-ink">
              {assignedCluster !== null ? `Domain ${assignedCluster + 1}` : "Unclustered"}
            </div>
          </div>
          <div className="rounded-lg border border-line bg-subtle/60 p-2.5">
            <div className="flex items-center gap-1 text-[11px] font-medium text-muted">
              <Tag className="h-3.5 w-3.5 text-secondary" />
              <span>Reference</span>
            </div>
            <div className="mt-1 font-medium text-ink">
              {referenceLabel || data?.reference_label || "Not annotated"}
            </div>
          </div>
        </div>

        {isLoading && <LoadingSkeleton className="h-52 w-full" />}
        {isError && (
          <div className="rounded-lg border border-tertiary/30 bg-tertiary-soft p-3 text-xs text-tertiary">
            Could not load spot details:{" "}
            {error instanceof Error ? error.message : "Backend request failed"}
          </div>
        )}

        {data && (
          <>
            {hasImage && data.image_patch_url && (
              <div className="rounded-lg border border-line p-2.5">
                <div className="mb-2 flex items-center justify-between text-xs font-medium text-ink">
                  <span className="flex items-center gap-1.5">
                    <Microscope className="h-3.5 w-3.5 text-accent" />
                    Histology Spot Patch
                  </span>
                  <span className="font-mono text-[11px] text-muted">
                    ({data.image_x?.toFixed(0)}, {data.image_y?.toFixed(0)}) px
                  </span>
                </div>
                <img
                  src={data.image_patch_url}
                  alt={`Histology patch for ${spotId}`}
                  className="h-36 w-full rounded-lg border border-line object-cover"
                />
              </div>
            )}

            <div className="grid grid-cols-3 gap-2 text-center">
              <div className="rounded-lg bg-subtle/70 p-2">
                <div className="text-[10px] uppercase text-muted">Coords</div>
                <div className="mt-0.5 font-mono text-xs font-semibold text-ink">
                  {data.x.toFixed(1)}, {data.y.toFixed(1)}
                </div>
              </div>
              <div className="rounded-lg bg-subtle/70 p-2">
                <div className="text-[10px] uppercase text-muted">RNA Sum</div>
                <div className="mt-0.5 font-mono text-xs font-semibold text-ink">
                  {data.summary_stats.total_rna_counts?.toLocaleString() ?? "—"}
                </div>
              </div>
              <div className="rounded-lg bg-subtle/70 p-2">
                <div className="text-[10px] uppercase text-muted">Detected</div>
                <div className="mt-0.5 font-mono text-xs font-semibold text-ink">
                  {data.summary_stats.detected_genes?.toLocaleString() ?? "—"}
                </div>
              </div>
            </div>

            <div>
              <div className="mb-2 flex items-center gap-1.5 text-xs font-medium text-ink">
                <Dna className="h-3.5 w-3.5 text-accent" />
                <span>Top Expressed RNA Features</span>
              </div>
              <div className="space-y-1.5">
                {data.top_rna_features.slice(0, 8).map((item) => {
                  const maxVal = data.top_rna_features[0]?.value || 1;
                  const pct = Math.min(100, Math.max(4, (item.value / maxVal) * 100));
                  return (
                    <div key={item.feature} className="text-xs">
                      <div className="flex justify-between text-[11px]">
                        <span className="truncate font-mono text-ink">{item.feature}</span>
                        <span className="font-mono text-muted">{item.value.toFixed(2)}</span>
                      </div>
                      <div className="mt-0.5 h-1.5 w-full overflow-hidden rounded-full bg-subtle">
                        <div className="h-full rounded-full bg-accent" style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {Object.entries(data.extra_omics_profiles).map(([modality, entries]) => (
              <div key={modality}>
                <div className="mb-2 flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide text-ink">
                  <span className="h-2 w-2 rounded-full bg-secondary" />
                  <span>Top {modality} Features</span>
                </div>
                <div className="space-y-1.5">
                  {entries.slice(0, 6).map((item) => {
                    const maxVal = entries[0]?.value || 1;
                    const pct = Math.min(100, Math.max(4, (item.value / Math.max(maxVal, 1e-6)) * 100));
                    return (
                      <div key={item.feature} className="text-xs">
                        <div className="flex justify-between text-[11px]">
                          <span className="truncate font-mono text-ink">{item.feature}</span>
                          <span className="font-mono text-muted">{item.value.toFixed(2)}</span>
                        </div>
                        <div className="mt-0.5 h-1.5 w-full overflow-hidden rounded-full bg-subtle">
                          <div className="h-full rounded-full bg-secondary" style={{ width: `${pct}%` }} />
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
