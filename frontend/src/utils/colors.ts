export const CLUSTER_PALETTE_LIGHT = [
  "#166E64",
  "#6B4FA3",
  "#B84A39",
  "#265D97",
  "#3F7D2E",
  "#B57B14",
  "#0F7A8A",
  "#9B2C78",
  "#C4451C",
  "#1E3F7A",
  "#2E6B3E",
  "#8C5A1B",
  "#1C857A",
  "#5B3E96",
  "#9E3329",
  "#2B6CB0",
  "#538226",
  "#A66E0C",
  "#145452",
  "#7A2E5C",
] as const;

export const CLUSTER_PALETTE_DARK = [
  "#82B9AF", // Teal
  "#ADA3CA", // Lavender
  "#D3A08C", // Clay
  "#7FA4C2", // Muted blue
  "#94AD84", // Moss green
  "#CBB06B", // Warm ochre
  "#70B0B1", // Seafoam slate
  "#BE98B8", // Dusty plum
  "#DB8C7E", // Terracotta
  "#7294B4", // Steel blue
  "#84A372", // Forest sage
  "#BA9856", // Bronze
  "#94C3BC", // Mineral jade
  "#9A91B9", // Muted iris
  "#C38272", // Sienna
  "#8EB1CB", // Mist blue
  "#A7BC93", // Lichen
  "#D9BE77", // Straw gold
  "#699D9A", // Deep spruce
  "#AE8D9E", // Mauve stone
] as const;

export const CLUSTER_PALETTE = CLUSTER_PALETTE_LIGHT;

export function getClusterColor(clusterIndex: number, theme: "light" | "dark" = "light"): string {
  const palette = theme === "dark" ? CLUSTER_PALETTE_DARK : CLUSTER_PALETTE_LIGHT;
  const idx = ((clusterIndex % palette.length) + palette.length) % palette.length;
  return palette[idx];
}

export function getChartTheme(theme: "light" | "dark") {
  const isDark = theme === "dark";
  return {
    isDark,
    text: isDark ? "#E9EDE9" : "#242B2A",
    secondaryText: isDark ? "#A1AFAC" : "#667370",
    plotBg: isDark ? "#1B2426" : "#F7F7F3",
    cardBg: isDark ? "#222C2E" : "#FFFFFF",
    grid: isDark ? "#2D393B" : "#E6EAE5",
    accent: isDark ? "#82B9AF" : "#397E78",
    secondary: isDark ? "#ADA3CA" : "#8D83AD",
    tertiary: isDark ? "#D3A08C" : "#BD816C",
    mutedBlue: isDark ? "#7FA4C2" : "#597F9C",
    mossGreen: isDark ? "#94AD84" : "#738B65",
    warmOchre: isDark ? "#CBB06B" : "#AE914B",
    hoverBg: isDark ? "#222C2E" : "#FFFFFF",
    hoverBorder: isDark ? "#344143" : "#DFE4DF",
    heatmapScale: isDark
      ? [
          [0, "#1B2426"],
          [0.35, "#2A4A48"],
          [0.7, "#4D8882"],
          [1, "#82B9AF"],
        ]
      : [
          [0, "#F7F7F3"],
          [0.35, "#CFE0DD"],
          [0.7, "#76ABA5"],
          [1, "#28645F"],
        ],
  };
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
