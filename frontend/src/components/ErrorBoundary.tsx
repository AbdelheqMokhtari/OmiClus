import React from "react";
import { AlertTriangle } from "lucide-react";

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends React.Component<
  { children: React.ReactNode },
  ErrorBoundaryState
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, message: "" };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, message: error.message || "Unexpected rendering error" };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="m-6 rounded-xl border border-tertiary/40 bg-tertiary-soft p-6 text-ink">
          <div className="flex items-center gap-2 font-medium text-tertiary">
            <AlertTriangle className="h-5 w-5" />
            <span>Visualization Error</span>
          </div>
          <p className="mt-2 text-sm text-muted">{this.state.message}</p>
          <button
            type="button"
            onClick={() => this.setState({ hasError: false, message: "" })}
            className="mt-4 rounded-lg bg-accent px-3 py-1.5 text-xs font-medium text-accent-contrast transition-colors duration-150 hover:bg-accent-hover"
          >
            Retry Section
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
