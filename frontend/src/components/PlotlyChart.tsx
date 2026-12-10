import { lazy, Suspense } from "react";
import { LoadingSkeleton } from "@/components/LoadingSkeleton";
import type { PlotlyChartProps } from "./PlotlyRenderer";

const PlotlyRenderer = lazy(() =>
  import("./PlotlyRenderer").then(({ PlotlyRenderer }) => ({ default: PlotlyRenderer }))
);

export function PlotlyChart(props: PlotlyChartProps) {
  return (
    <Suspense fallback={<LoadingSkeleton className={props.className ?? "h-full w-full"} />}>
      <PlotlyRenderer {...props} />
    </Suspense>
  );
}
