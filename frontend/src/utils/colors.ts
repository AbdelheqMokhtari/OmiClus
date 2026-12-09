/**
 * Colorblind-accessible scientific cluster palette (Okabe-Ito + Paul Tol + high-contrast extensions).
 * Cluster colors remain consistent across spatial maps, t-SNE/PCA plots, bar charts, and badges.
 */
export const CLUSTER_PALETTE = [
  "#0F766E", // Deep Teal
  "#2563EB", // Royal Blue
  "#D97706", // Amber
  "#7C3AED", // Violet
  "#DC2626", // Crimson
  "#0891B2", // Cyan
  "#DB2777", // Magenta
  "#65A30D", // Olive Green
  "#EA580C", // Burnt Orange
  "#4F46E5", // Indigo
  "#059669", // Emerald
  "#9333EA", // Purple
  "#B45309", // Ochre
  "#0284C7", // Sky Blue
  "#E11D48", // Rose
  "#475569", // Slate
  "#14B8A6", // Bright Teal
  "#F59E0B", // Gold
  "#6366F1", // Periwinkle
  "#10B981", // Mint
] as const;

export function getClusterColor(clusterIndex: number): string {
  const idx = ((clusterIndex % CLUSTER_PALETTE.length) + CLUSTER_PALETTE.length) % CLUSTER_PALETTE.length;
  return CLUSTER_PALETTE[idx];
}

export function formatMetric(val: number | null | undefined, digits = 4): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  return val.toFixed(digits);
}

export function formatMetricWithStd(
  val: number | null | undefined,
  std: number | null | undefined,
  digits = 3
): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  if (std !== null && std !== undefined && !Number.isNaN(std)) {
    return `${val.toFixed(digits)} ± ${std.toFixed(digits)}`;
  }
  return val.toFixed(digits);
}
