import React from "react";

export const LoadingSkeleton: React.FC<{ className?: string }> = ({ className = "h-48 w-full" }) => (
  <div
    className={`animate-pulse rounded-xl bg-subtle ${className}`}
    aria-hidden="true"
  />
);
