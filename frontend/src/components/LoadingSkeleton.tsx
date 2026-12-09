import React from "react";

export const LoadingSkeleton: React.FC<{ className?: string }> = ({ className = "h-48 w-full" }) => (
  <div
    className={`animate-pulse rounded-xl bg-slate-200/70 dark:bg-slate-800/70 ${className}`}
    aria-hidden="true"
  />
);
