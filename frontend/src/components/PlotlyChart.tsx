import React, { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";
import type { Config, Data, Layout } from "plotly.js";

interface PlotlyChartProps {
  data: Data[];
  layout: Partial<Layout>;
  config?: Partial<Config>;
  className?: string;
  onPointClick?: (point: { customdata?: unknown; pointIndex?: number; x?: number; y?: number }) => void;
}

export const PlotlyChart: React.FC<PlotlyChartProps> = React.memo(
  ({ data, layout, config, className = "w-full h-full", onPointClick }) => {
    const containerRef = useRef<HTMLDivElement | null>(null);
    const onClickRef = useRef(onPointClick);
    onClickRef.current = onPointClick;

    useEffect(() => {
      const el = containerRef.current;
      if (!el) return;

      const mergedConfig: Partial<Config> = {
        responsive: true,
        displaylogo: false,
        modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d"],
        toImageButtonOptions: {
          format: "png",
          filename: "spatial_lmgec_plot",
          scale: 2,
        },
        ...config,
      };

      const mergedLayout: Partial<Layout> = {
        ...layout,
        font: {
          family: '"Geist Sans", system-ui, sans-serif',
          size: 11,
          ...layout.font,
        },
        hoverlabel: {
          font: { family: '"Geist Mono", monospace', size: 11 },
          ...layout.hoverlabel,
        },
      };

      void Plotly.react(el, data, mergedLayout, mergedConfig);

      const handleClick = (evt: Plotly.PlotMouseEvent) => {
        if (!evt.points?.length || !onClickRef.current) return;
        const pt = evt.points[0];
        onClickRef.current({
          customdata: pt.customdata,
          pointIndex: pt.pointIndex,
          x: typeof pt.x === "number" ? pt.x : undefined,
          y: typeof pt.y === "number" ? pt.y : undefined,
        });
      };

      const plotlyEl = el as unknown as Plotly.PlotlyHTMLElement;
      plotlyEl.removeAllListeners?.("plotly_click");
      plotlyEl.on("plotly_click", handleClick);

      const observer = new ResizeObserver(() => {
        Plotly.Plots.resize(el);
      });
      observer.observe(el);

      return () => {
        observer.disconnect();
      };
    }, [data, layout, config]);

    useEffect(() => {
      const el = containerRef.current;
      return () => {
        if (el) Plotly.purge(el);
      };
    }, []);

    return <div ref={containerRef} className={className} />;
  }
);

PlotlyChart.displayName = "PlotlyChart";
