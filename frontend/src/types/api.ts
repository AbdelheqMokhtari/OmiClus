export interface ModalityInfo {
  key: string;
  label: string;
  kind: "rna" | "adt" | "atac" | "image" | "spatial";
  shape: number[];
  description: string;
}

export interface DatasetSummary {
  id: string;
  title: string;
  tissue: string;
  technology: string;
  description: string;
  n_spots: number;
  n_rna_features: number;
  extra_omics: string[];
  has_image: boolean;
  image_kind?: string | null;
  has_reference_labels: boolean;
  n_reference_classes: number;
  default_k: number;
  modalities: ModalityInfo[];
  paper_reference?: string | null;
}

export interface HistogramData {
  centers: number[];
  counts: number[];
}

export interface DomainCount {
  label: string;
  count: number;
}

export interface ReferencePreview {
  has_reference: boolean;
  domain_counts: DomainCount[];
  spot_ids: string[];
  spatial_coords: [number, number][];
  image_coords?: [number, number][] | null;
  reference_labels: Array<string | null>;
}

export interface DatasetDetail extends DatasetSummary {
  reference_annotation: Record<string, unknown>;
  checks: Record<string, { ok: boolean; detail: string }>;
  image_dimensions?: [number, number] | null;
  feature_summary: Record<
    string,
    {
      mean_total: number;
      median_total: number;
      mean_detected?: number;
      total_hist: HistogramData;
    }
  >;
  reference_preview?: ReferencePreview | null;
}

export interface CustomViewInfo {
  name: string;
  dataset_id: string;
  source: string;
  n_spots: number;
  n_features: number;
  description: string;
  saved_to_disk: boolean;
  config: Record<string, unknown>;
}

export interface CustomViewCreatePayload {
  name: string;
  source: "rna" | "adt" | "atac" | "image" | "graph";
  backbone?: "resnet18" | "resnet50" | "vgg16";
  base_view?: string | null;
  dimensions: number;
  max_features: number;
  normalization: "auto" | "counts" | "none";
  patch_radius: number;
  reduce_pca: boolean;
  normalize_vector: boolean;
  apply_graph: boolean;
  graph_type: "knn" | "mutual_knn" | "radius" | "gaussian" | "delaunay" | "gabriel";
  neighbors: number;
  graph_radius?: number | null;
  beta?: number;
  seed: number;
}

export interface SampleListItem {
  index: number;
  spot_id: string;
  x: number;
  y: number;
  image_x?: number | null;
  image_y?: number | null;
  reference_label?: string | null;
  total_counts?: number | null;
  detected_genes?: number | null;
}

export interface SamplesPage {
  dataset_id: string;
  total: number;
  offset: number;
  limit: number;
  items: SampleListItem[];
}

export interface FeatureEntry {
  feature: string;
  value: number;
}

export interface SampleDetail {
  dataset_id: string;
  index: number;
  spot_id: string;
  x: number;
  y: number;
  image_x?: number | null;
  image_y?: number | null;
  reference_label?: string | null;
  has_image_patch: boolean;
  image_patch_url?: string | null;
  summary_stats: Record<string, number>;
  top_rna_features: FeatureEntry[];
  extra_omics_profiles: Record<string, FeatureEntry[]>;
}

export interface ViewInfo {
  name: string;
  n_spots: number;
  n_features: number;
  description: string;
}

export interface PreparedViewsResponse {
  prep_id: string;
  dataset_id: string;
  views: ViewInfo[];
  graph_nnz: number;
  graph_type: string;
  config: Record<string, unknown>;
}

export interface ClusterCount {
  cluster: number;
  count: number;
  percentage: number;
}

export interface ExperimentSummary {
  result_id: string;
  dataset_id: string;
  title: string;
  is_precomputed: boolean;
  saved_to_disk?: boolean;
  selection: string;
  views: string[];
  k: number;
  n_spots: number;
  metrics: Record<string, number | null>;
  weights: Record<string, number>;
  elapsed_seconds?: number | null;
  timestamp?: string | null;
}

export interface ClusteringResultResponse {
  result_id: string;
  dataset_id: string;
  title: string;
  is_precomputed: boolean;
  saved_to_disk?: boolean;
  k: number;
  n_runs?: number;
  n_spots: number;
  seed: number;
  views: string[];
  view_descriptions: Record<string, string>;
  weights: Record<string, number>;
  metrics: Record<string, number | null>;
  metrics_std?: Record<string, number | null>;
  reference_labels_available: boolean;
  reference_annotation: Record<string, unknown>;
  embedding_nature: string;
  config: Record<string, unknown>;
  logs: Array<{
    iteration: number;
    loss: number;
    changed_assignments: number;
    relative_loss_change: number | null;
  }>;
  cluster_sizes: ClusterCount[];
  elapsed_seconds?: number | null;
  spot_ids: string[];
  labels: number[];
  cluster_color_indices?: Record<number, number>;
  matched_reference_labels?: Record<number, string>;
  reference_labels?: Array<string | null> | null;
  spatial_coords: [number, number][];
  image_coords?: [number, number][] | null;
  umap_coords: [number, number][];
  tsne_coords: [number, number][];
  pca_coords: [number, number][];
}

export interface JobStatusResponse {
  job_id: string;
  job_type: string;
  status: "queued" | "running" | "completed" | "failed";
  message: string;
  result_id?: string | null;
  data?: Record<string, unknown> | null;
  error?: string | null;
}

export interface ClusteringRunPayload {
  dataset_id: string;
  k: number;
  selected_views?: string[];
  selection?: string;
  dimensions: number;
  max_features: number;
  neighbors: number;
  graph_type: "knn" | "mutual_knn" | "radius" | "gaussian" | "delaunay" | "gabriel";
  graph_radius?: number | null;
  normalization: "auto" | "counts" | "none";
  patch_radius: number;
  temperature: number;
  embedding_dim?: number | null;
  max_iter: number;
  tolerance: number;
  seed: number | null;
  n_runs?: number;
}
