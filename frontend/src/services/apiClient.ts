import type {
  ClusteringResultResponse,
  ClusteringRunPayload,
  CustomViewCreatePayload,
  CustomViewInfo,
  DatasetDetail,
  DatasetSummary,
  ExperimentSummary,
  JobStatusResponse,
  PreparedViewsResponse,
  SampleDetail,
  SamplesPage,
} from "@/types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ?? "";
const FORCE_STATIC = import.meta.env.VITE_STATIC_MODE === "true";

export function isStaticMode(): boolean {
  return FORCE_STATIC;
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export const api = {
  async listDatasets(): Promise<DatasetSummary[]> {
    if (isStaticMode()) {
      return fetchJson<DatasetSummary[]>("/demo-data/datasets.json");
    }
    return fetchJson<DatasetSummary[]>(`${API_BASE}/api/datasets`);
  },

  async getDatasetDetail(datasetId: string): Promise<DatasetDetail> {
    if (isStaticMode()) {
      return fetchJson<DatasetDetail>(`/demo-data/datasets/${datasetId}.json`);
    }
    return fetchJson<DatasetDetail>(`${API_BASE}/api/datasets/${datasetId}`);
  },

  getDatasetImageUrl(datasetId: string, variant: "lowres" | "hires" | "overview" = "lowres"): string {
    if (isStaticMode()) {
      return `/demo-data/images/${datasetId}.png`;
    }
    return `${API_BASE}/api/datasets/${datasetId}/image?variant=${variant}`;
  },

  async listSamples(
    datasetId: string,
    offset = 0,
    limit = 100,
    search = ""
  ): Promise<SamplesPage> {
    if (isStaticMode()) {
      const allMap = await fetchJson<Record<string, SampleDetail>>(`/demo-data/samples/${datasetId}.json`);
      let entries = Object.values(allMap);
      if (search.trim()) {
        const q = search.trim().toLowerCase();
        entries = entries.filter((s) => s.spot_id.toLowerCase().includes(q));
      }
      const slice = entries.slice(offset, offset + limit).map((s) => ({
        index: s.index,
        spot_id: s.spot_id,
        x: s.x,
        y: s.y,
        image_x: s.image_x,
        image_y: s.image_y,
        reference_label: s.reference_label,
        total_counts: s.summary_stats.total_rna_counts ?? null,
        detected_genes: s.summary_stats.detected_genes ?? null,
      }));
      return { dataset_id: datasetId, total: entries.length, offset, limit, items: slice };
    }
    const params = new URLSearchParams({
      offset: String(offset),
      limit: String(limit),
      search,
    });
    return fetchJson<SamplesPage>(`${API_BASE}/api/datasets/${datasetId}/samples?${params.toString()}`);
  },

  async getSampleDetail(datasetId: string, sampleId: string): Promise<SampleDetail | null> {
    if (isStaticMode()) {
      const allMap = await fetchJson<Record<string, SampleDetail>>(`/demo-data/samples/${datasetId}.json`);
      return allMap[sampleId] ?? null;
    }
    const detail = await fetchJson<SampleDetail>(`${API_BASE}/api/samples/${datasetId}/${encodeURIComponent(sampleId)}`);
    if (detail.image_patch_url && API_BASE) {
      detail.image_patch_url = `${API_BASE}${detail.image_patch_url}`;
    }
    return detail;
  },

  async listExperiments(): Promise<ExperimentSummary[]> {
    if (isStaticMode()) {
      return fetchJson<ExperimentSummary[]>("/demo-data/experiments.json");
    }
    return fetchJson<ExperimentSummary[]>(`${API_BASE}/api/experiments`);
  },

  async getResult(resultId: string): Promise<ClusteringResultResponse> {
    if (isStaticMode()) {
      return fetchJson<ClusteringResultResponse>(`/demo-data/results/${resultId}.json`);
    }
    return fetchJson<ClusteringResultResponse>(`${API_BASE}/api/results/${resultId}`);
  },

  async prepareViews(
    datasetId: string,
    payload: {
      dimensions: number;
      max_features: number;
      neighbors: number;
      graph_type: string;
      graph_radius?: number | null;
      normalization: string;
      patch_radius: number;
      seed: number;
    }
  ): Promise<PreparedViewsResponse> {
    const job = await fetchJson<JobStatusResponse>(`${API_BASE}/api/datasets/${datasetId}/prepare`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const done = await pollJob(job.job_id);
    return done.data as unknown as PreparedViewsResponse;
  },

  async runClustering(payload: ClusteringRunPayload): Promise<ClusteringResultResponse> {
    const job = await fetchJson<JobStatusResponse>(`${API_BASE}/api/clustering/run`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const done = await pollJob(job.job_id);
    if (!done.result_id) throw new Error("Clustering completed without result_id");
    return api.getResult(done.result_id);
  },

  async runElbow(payload: {
    dataset_id: string;
    selected_views?: string[];
    dimensions: number;
    max_features: number;
    normalization: string;
    seed: number;
    min_k?: number;
    max_k?: number;
  }): Promise<{
    ks: number[];
    inertias: number[];
    silhouettes: Array<number | null>;
    spatial_coherences: Array<number | null>;
    nmis: Array<number | null>;
    aris: Array<number | null>;
    has_reference: boolean;
  }> {
    const job = await fetchJson<JobStatusResponse>(`${API_BASE}/api/research/elbow`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const done = await pollJob(job.job_id);
    return done.data as {
      ks: number[];
      inertias: number[];
      silhouettes: Array<number | null>;
      spatial_coherences: Array<number | null>;
      nmis: Array<number | null>;
      aris: Array<number | null>;
      has_reference: boolean;
    };
  },

  async runOptuna(payload: {
    dataset_id: string;
    k: number;
    search_k?: boolean;
    min_k?: number;
    max_k?: number;
    selected_views?: string[];
    selection: string;
    metric: string;
    n_trials: number;
    dimensions: number;
    max_features: number;
    graph_type: string;
    normalization: string;
    patch_radius: number;
    seed: number;
  }): Promise<{
    k: number;
    search_k: boolean;
    metric: string;
    best_value: number;
    best_params: Record<string, number>;
    n_trials: number;
    trials: Array<{ trial: number; value: number; params: Record<string, number> }>;
  }> {
    const job = await fetchJson<JobStatusResponse>(`${API_BASE}/api/research/optuna`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const done = await pollJob(job.job_id);
    return done.data as {
      k: number;
      search_k: boolean;
      metric: string;
      best_value: number;
      best_params: Record<string, number>;
      n_trials: number;
      trials: Array<{ trial: number; value: number; params: Record<string, number> }>;
    };
  },

  async saveExperiment(resultId: string): Promise<ClusteringResultResponse> {
    return fetchJson<ClusteringResultResponse>(`${API_BASE}/api/results/${resultId}/save`, {
      method: "POST",
    });
  },

  async deleteExperiment(resultId: string): Promise<ExperimentSummary[]> {
    return fetchJson<ExperimentSummary[]>(`${API_BASE}/api/results/${resultId}`, {
      method: "DELETE",
    });
  },

  getExportUrl(resultId: string, fmt: "csv" | "mat"): string {
    return `${API_BASE}/api/results/${resultId}/export/${fmt}`;
  },

  async uploadDataset(formData: FormData): Promise<DatasetSummary> {
    return fetchJson<DatasetSummary>(`${API_BASE}/api/datasets/upload`, {
      method: "POST",
      body: formData,
    });
  },

  async listCustomViews(datasetId: string): Promise<CustomViewInfo[]> {
    return fetchJson<CustomViewInfo[]>(`${API_BASE}/api/datasets/${datasetId}/views`);
  },

  async createCustomView(datasetId: string, payload: CustomViewCreatePayload): Promise<CustomViewInfo> {
    const job = await fetchJson<JobStatusResponse>(`${API_BASE}/api/datasets/${datasetId}/views`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const done = await pollJob(job.job_id);
    return done.data as unknown as CustomViewInfo;
  },

  async saveCustomViews(datasetId: string): Promise<CustomViewInfo[]> {
    return fetchJson<CustomViewInfo[]>(`${API_BASE}/api/datasets/${datasetId}/views/save`, {
      method: "POST",
    });
  },

  async saveCustomView(datasetId: string, viewName: string): Promise<CustomViewInfo[]> {
    return fetchJson<CustomViewInfo[]>(
      `${API_BASE}/api/datasets/${datasetId}/views/${encodeURIComponent(viewName)}/save`,
      { method: "POST" }
    );
  },

  async deleteCustomView(datasetId: string, viewName: string): Promise<CustomViewInfo[]> {
    return fetchJson<CustomViewInfo[]>(
      `${API_BASE}/api/datasets/${datasetId}/views/${encodeURIComponent(viewName)}`,
      { method: "DELETE" }
    );
  },
};

async function pollJob(jobId: string, intervalMs = 350, maxAttempts = 400): Promise<JobStatusResponse> {
  for (let i = 0; i < maxAttempts; i++) {
    const status = await fetchJson<JobStatusResponse>(`${API_BASE}/api/jobs/${jobId}`);
    if (status.status === "completed") return status;
    if (status.status === "failed") throw new Error(status.error || "Background job failed");
    await new Promise((r) => setTimeout(r, intervalMs));
  }
  throw new Error("Timed out waiting for background job");
}
