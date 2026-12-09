"""Pydantic schemas for the Spatial LMGEC research API."""
from typing import Any, Literal
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = "spatial-lmgec-api"
    datasets_available: int
    precomputed_available: int


class ModalityInfo(BaseModel):
    key: str
    label: str
    kind: Literal["rna", "adt", "atac", "image", "spatial"]
    shape: list[int]
    description: str


class DatasetSummary(BaseModel):
    id: str
    title: str
    tissue: str
    technology: str
    description: str
    n_spots: int
    n_rna_features: int
    extra_omics: list[str]
    has_image: bool
    image_kind: str | None = None
    has_reference_labels: bool
    n_reference_classes: int = 0
    default_k: int
    modalities: list[ModalityInfo]
    paper_reference: str | None = None


class DomainCount(BaseModel):
    label: str
    count: int


class ReferencePreview(BaseModel):
    has_reference: bool
    domain_counts: list[DomainCount] = Field(default_factory=list)
    spot_ids: list[str] = Field(default_factory=list)
    spatial_coords: list[list[float]] = Field(default_factory=list)
    image_coords: list[list[float]] | None = None
    reference_labels: list[str | None] = Field(default_factory=list)


class DatasetDetail(DatasetSummary):
    reference_annotation: dict[str, Any] = Field(default_factory=dict)
    checks: dict[str, Any] = Field(default_factory=dict)
    image_dimensions: list[int] | None = None
    feature_summary: dict[str, Any] = Field(default_factory=dict)
    reference_preview: ReferencePreview | None = None


class SampleListItem(BaseModel):
    index: int
    spot_id: str
    x: float
    y: float
    image_x: float | None = None
    image_y: float | None = None
    reference_label: str | None = None
    total_counts: float | None = None
    detected_genes: int | None = None


class SamplesPage(BaseModel):
    dataset_id: str
    total: int
    offset: int
    limit: int
    items: list[SampleListItem]


class FeatureEntry(BaseModel):
    feature: str
    value: float


class SampleDetail(BaseModel):
    dataset_id: str
    index: int
    spot_id: str
    x: float
    y: float
    image_x: float | None = None
    image_y: float | None = None
    reference_label: str | None = None
    has_image_patch: bool = False
    image_patch_url: str | None = None
    summary_stats: dict[str, float | int] = Field(default_factory=dict)
    top_rna_features: list[FeatureEntry] = Field(default_factory=list)
    extra_omics_profiles: dict[str, list[FeatureEntry]] = Field(default_factory=dict)


class CustomViewCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    source: Literal["rna", "adt", "atac", "image", "graph"]
    backbone: Literal["resnet18", "resnet50", "vgg16"] = "resnet18"
    base_view: str | None = None
    dimensions: int = Field(default=32, ge=1, le=512)
    max_features: int = Field(default=2000, ge=50, le=50000)
    normalization: Literal["auto", "counts", "none"] = "auto"
    patch_radius: int = Field(default=32, ge=4, le=256)
    reduce_pca: bool = True
    normalize_vector: bool = True
    apply_graph: bool = False
    graph_type: Literal["knn", "mutual_knn", "radius", "gaussian", "delaunay", "gabriel"] = "knn"
    neighbors: int = Field(default=6, ge=1, le=100)
    graph_radius: float | None = Field(default=None, ge=0.0)
    beta: float = Field(default=1.0, ge=0.0)
    seed: int = Field(default=0, ge=0)


class CustomViewInfo(BaseModel):
    name: str
    dataset_id: str
    source: str
    n_spots: int
    n_features: int
    description: str
    saved_to_disk: bool = False
    config: dict[str, Any] = Field(default_factory=dict)


class ViewInfo(BaseModel):
    name: str
    n_spots: int
    n_features: int
    description: str


class PrepareRequest(BaseModel):
    dimensions: int = Field(default=32, ge=1, le=256)
    max_features: int = Field(default=2000, ge=100, le=50000)
    neighbors: int = Field(default=6, ge=1, le=100)
    graph_type: Literal["knn", "mutual_knn", "radius", "gaussian", "delaunay", "gabriel"] = "knn"
    graph_radius: float | None = Field(default=None, ge=0.0)
    normalization: Literal["auto", "counts", "none"] = "auto"
    patch_radius: int = Field(default=32, ge=1, le=256)
    seed: int = Field(default=0, ge=0)


class PreparedViewsResponse(BaseModel):
    prep_id: str
    dataset_id: str
    views: list[ViewInfo]
    graph_nnz: int
    graph_type: str
    config: PrepareRequest


class ClusteringRunRequest(BaseModel):
    dataset_id: str
    k: int = Field(ge=2, le=50)
    selected_views: list[str] | None = None
    selection: str = "all"
    dimensions: int = Field(default=32, ge=1, le=256)
    max_features: int = Field(default=2000, ge=100, le=50000)
    neighbors: int = Field(default=6, ge=1, le=100)
    graph_type: Literal["knn", "mutual_knn", "radius", "gaussian", "delaunay", "gabriel"] = "knn"
    graph_radius: float | None = Field(default=None, ge=0.0)
    normalization: Literal["auto", "counts", "none"] = "auto"
    patch_radius: int = Field(default=32, ge=1, le=256)
    temperature: float = Field(default=10.0, gt=0.0)
    embedding_dim: int | None = Field(default=None, ge=1, le=512)
    max_iter: int = Field(default=30, ge=1, le=500)
    tolerance: float = Field(default=1e-6, ge=0.0)
    seed: int | None = Field(default=None, ge=0)
    n_runs: int = Field(default=1, ge=1, le=20)


class JobStatusResponse(BaseModel):
    job_id: str
    job_type: str
    status: Literal["queued", "running", "completed", "failed"]
    message: str = ""
    result_id: str | None = None
    data: dict[str, Any] | None = None
    error: str | None = None


class ClusterCount(BaseModel):
    cluster: int
    count: int
    percentage: float


class ExperimentSummary(BaseModel):
    result_id: str
    dataset_id: str
    title: str
    is_precomputed: bool = False
    saved_to_disk: bool = False
    selection: str
    views: list[str]
    k: int
    n_spots: int
    metrics: dict[str, float | None]
    weights: dict[str, float]
    elapsed_seconds: float | None = None
    timestamp: str | None = None


class ClusteringResultResponse(BaseModel):
    result_id: str
    dataset_id: str
    title: str
    is_precomputed: bool = False
    saved_to_disk: bool = False
    k: int
    n_runs: int = 1
    n_spots: int
    seed: int
    views: list[str]
    view_descriptions: dict[str, str]
    weights: dict[str, float]
    metrics: dict[str, float | None]
    metrics_std: dict[str, float | None] = Field(default_factory=dict)
    reference_labels_available: bool
    reference_annotation: dict[str, Any] = Field(default_factory=dict)
    embedding_nature: str
    config: dict[str, Any]
    logs: list[dict[str, Any]] = Field(default_factory=list)
    cluster_sizes: list[ClusterCount]
    elapsed_seconds: float | None = None
    spot_ids: list[str]
    labels: list[int]
    cluster_color_indices: dict[int, int] = Field(default_factory=dict)
    matched_reference_labels: dict[int, str] = Field(default_factory=dict)
    reference_labels: list[str | None] | None = None
    spatial_coords: list[list[float]]
    image_coords: list[list[float]] | None = None
    umap_coords: list[list[float]] = Field(default_factory=list)
    tsne_coords: list[list[float]]
    pca_coords: list[list[float]]


class ElbowRequest(BaseModel):
    dataset_id: str
    selected_views: list[str] | None = None
    dimensions: int = Field(default=32, ge=1, le=256)
    max_features: int = Field(default=2000, ge=100, le=50000)
    normalization: Literal["auto", "counts", "none"] = "auto"
    seed: int = Field(default=0, ge=0)
    min_k: int = Field(default=2, ge=2, le=20)
    max_k: int = Field(default=15, ge=3, le=30)


class OptunaRequest(BaseModel):
    dataset_id: str
    k: int = Field(default=5, ge=2, le=50)
    search_k: bool = False
    min_k: int = Field(default=2, ge=2, le=40)
    max_k: int = Field(default=16, ge=3, le=50)
    selected_views: list[str] | None = None
    selection: str = "molecular"
    metric: Literal["silhouette", "spatial_neighbor_coherence", "calinski_harabasz", "davies_bouldin"] = "silhouette"
    n_trials: int = Field(default=15, ge=2, le=500)
    dimensions: int = Field(default=32, ge=1, le=256)
    max_features: int = Field(default=2000, ge=100, le=50000)
    graph_type: Literal["knn", "mutual_knn", "radius", "gaussian", "delaunay", "gabriel"] = "knn"
    normalization: Literal["auto", "counts", "none"] = "auto"
    patch_radius: int = Field(default=32, ge=1, le=256)
    seed: int = Field(default=0, ge=0)
