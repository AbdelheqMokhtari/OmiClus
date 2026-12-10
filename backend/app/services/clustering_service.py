"""Clustering orchestration, view caching, 2D projection, and research tools."""
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from io import BytesIO
import json
from pathlib import Path
import secrets
from threading import Lock
from typing import Any
import uuid

import numpy as np
from PIL import Image
from scipy import sparse
from scipy.optimize import linear_sum_assignment
from sklearn import metrics as sk_metrics
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA, TruncatedSVD
from sklearn.manifold import TSNE
import torch
from threadpoolctl import threadpool_limits

from src.labels import reference_mask
from src.metrics import evaluate
from src.pipeline import Run, run as run_lmgec_pipeline, write_mat
from src.views import adt_view, build_views, molecular_view, spatial_graph
from backend.app.schemas.models import (
    ClusterCount,
    ClusteringResultResponse,
    ClusteringRunRequest,
    CustomViewCreateRequest,
    CustomViewInfo,
    ElbowRequest,
    ExperimentSummary,
    OptunaRequest,
    PrepareRequest,
    PreparedViewsResponse,
    ViewInfo,
)
from backend.app.services.dataset_service import (
    DATASET_CATALOG,
    format_display_reference_labels,
    get_dataset,
)


@dataclass
class CachedPrep:
    prep_id: str
    dataset_id: str
    views: dict[str, np.ndarray]
    descriptions: dict[str, str]
    graph: Any
    graph_nnz: int
    config: PrepareRequest


@dataclass
class CachedResult:
    response: ClusteringResultResponse
    run_obj: Run | None
    timestamp: str


_PREP_CACHE: dict[tuple[Any, ...], CachedPrep] = {}
_RESULT_CACHE: dict[str, CachedResult] = {}
_CUSTOM_VIEWS: dict[str, dict[str, "CachedCustomView"]] = {}
_CACHE_LOCK = Lock()
_SAVED_VIEWS_ROOT = Path(__file__).resolve().parents[3] / "outputs_local" / "saved_views"
_SAVED_EXPERIMENTS_ROOT = Path(__file__).resolve().parents[3] / "outputs_local" / "saved_experiments"
_EXPERIMENTS_LOADED = False


@dataclass
class CachedCustomView:
    name: str
    dataset_id: str
    source: str
    matrix: np.ndarray
    description: str
    saved_to_disk: bool
    config: dict[str, Any]
    base_matrix: np.ndarray | None = None


def _spatial_graph_with_beta(
    coords: np.ndarray,
    neighbors: int = 6,
    graph_type: str = "knn",
    radius: float | None = None,
    beta: float = 1.0,
) -> sparse.csr_matrix:
    """Build symmetric degree-normalized spatial graph D^{-1/2}(A_off + beta*I)D^{-1/2}."""
    base = spatial_graph(coords, neighbors=neighbors, graph_type=graph_type, radius=radius)
    if abs(beta - 1.0) < 1e-9:
        return base
    # Recover unweighted/weighted off-diagonal structure from base by zeroing diagonal,
    # then add beta * I and re-normalize symmetrically.
    a_off = base.tolil(copy=True)
    a_off.setdiag(0.0)
    a_off = a_off.tocsr()
    if beta > 0:
        a_self = (a_off + sparse.eye(len(coords), format="csr") * float(beta)).tocsr()
    else:
        a_self = a_off
    degree = np.asarray(a_self.sum(axis=1)).ravel()
    inv_sqrt = np.where(degree > 0, 1.0 / np.sqrt(np.maximum(degree, 1e-12)), 0.0)
    d = sparse.diags(inv_sqrt)
    return (d @ a_self @ d).tocsr()


def _extract_vision_features(
    image: Any,
    coords: np.ndarray,
    scale: float = 1.0,
    radius: int = 32,
    backbone: str = "resnet18",
    batch_size: int = 32,
) -> np.ndarray:
    """Extract spot-patch features using ResNet18, ResNet50, or VGG16 without classification head."""
    from torchvision.models import (
        ResNet18_Weights,
        ResNet50_Weights,
        VGG16_Weights,
        resnet18,
        resnet50,
        vgg16,
    )

    if hasattr(image, "seek"):
        image.seek(0)
    tissue = Image.open(image).convert("RGB")
    pixels = np.asarray(coords) * scale
    inside = (
        (pixels[:, 0] >= 0)
        & (pixels[:, 0] < tissue.width)
        & (pixels[:, 1] >= 0)
        & (pixels[:, 1] < tissue.height)
    )
    if not inside.all():
        raise ValueError(
            f"{int((~inside).sum())} spot centers fall outside the image. Check coordinates and scale."
        )

    if backbone == "resnet50":
        weights = ResNet50_Weights.DEFAULT
        model = resnet50(weights=weights)
        model.fc = torch.nn.Identity()
    elif backbone == "vgg16":
        weights = VGG16_Weights.DEFAULT
        model = vgg16(weights=weights)
        model.classifier[6] = torch.nn.Identity()
    else:
        weights = ResNet18_Weights.DEFAULT
        model = resnet18(weights=weights)
        model.fc = torch.nn.Identity()

    model.eval()
    transform = weights.transforms()
    embeddings = []
    with torch.inference_mode():
        for start in range(0, len(pixels), batch_size):
            patches = []
            for x, y in pixels[start : start + batch_size]:
                xi, yi = int(round(x)), int(round(y))
                patches.append(transform(tissue.crop((xi - radius, yi - radius, xi + radius, yi + radius))))
            embeddings.append(model(torch.stack(patches)).numpy())
    return np.concatenate(embeddings)


def _encode_tissue_view(ds, radius: int, backbone: str) -> np.ndarray:
    coords = ds.image_coords if ds.image_coords is not None else ds.coords
    scale = 1.0 if ds.image_coords is not None else ds.image_scale
    return _extract_vision_features(ds.image, coords, scale, radius, backbone=backbone)


@lru_cache(maxsize=2)
def _benchmark_vision_features(
    dataset_id: str, radius: int, backbone: str, image_version: tuple[int, int]
) -> np.ndarray:
    """Reuse patch encodings across PCA and graph settings. The file version is part of the key."""
    return _encode_tissue_view(get_dataset(dataset_id), radius, backbone)


def _relabel_hungarian(
    pred_labels: np.ndarray, ds_labels: np.ndarray | None
) -> tuple[np.ndarray, dict[int, int], dict[int, str]]:
    """Reorder predicted cluster IDs via 1-to-1 Hungarian matching so numbers and colors match reference domains."""
    k_pred = int(np.max(pred_labels)) + 1 if len(pred_labels) else 0
    default_colors = {c: c for c in range(k_pred)}
    if ds_labels is None:
        return pred_labels, default_colors, {}
    display_refs = format_display_reference_labels(ds_labels)
    rmask = np.array([v is not None for v in display_refs], dtype=bool)
    if rmask.sum() < 2:
        return pred_labels, default_colors, {}
    non_empty = [v for v in display_refs if v is not None]
    if all(v.isdigit() for v in non_empty):
        ref_names = np.array(sorted(set(non_empty), key=int))
    else:
        ref_names = np.array(sorted(set(non_empty)))
    if len(ref_names) < 2:
        return pred_labels, default_colors, {}
    name_to_idx = {name: idx for idx, name in enumerate(ref_names)}
    truth = np.array([name_to_idx[display_refs[i]] for i in np.flatnonzero(rmask)], dtype=int)
    pred_sub = pred_labels[rmask]
    unique_pred, pred_inv = np.unique(pred_sub, return_inverse=True)
    contingency = sk_metrics.cluster.contingency_matrix(truth, pred_inv)
    rows, cols = linear_sum_assignment(-contingency)

    old_to_new: dict[int, int] = {}
    label_map: dict[int, str] = {}
    used_new: set[int] = set()
    for r, col_idx in zip(rows, cols):
        old_c = int(unique_pred[col_idx])
        new_c = int(r)
        old_to_new[old_c] = new_c
        label_map[new_c] = str(ref_names[r])
        used_new.add(new_c)

    next_id = len(ref_names)
    for c in range(k_pred):
        if c not in old_to_new:
            while next_id in used_new:
                next_id += 1
            old_to_new[c] = next_id
            used_new.add(next_id)

    reordered = np.array([old_to_new.get(int(c), int(c)) for c in pred_labels], dtype=int)
    # Compact indices if k_pred < len(ref_names) while preserving matched IDs
    color_map = {c: c for c in np.unique(reordered).tolist()}
    return reordered, color_map, label_map


def _ensure_saved_views_loaded(dataset_id: str) -> None:
    with _CACHE_LOCK:
        if dataset_id in _CUSTOM_VIEWS:
            return
        _CUSTOM_VIEWS[dataset_id] = {}
    folder = _SAVED_VIEWS_ROOT / dataset_id
    manifest_path = folder / "manifest.json"
    if not manifest_path.exists():
        return
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    loaded: dict[str, CachedCustomView] = {}
    for item in manifest.get("views", []):
        npy_path = folder / item["file"]
        if npy_path.exists():
            mat = np.load(npy_path, allow_pickle=False)
            loaded[item["name"]] = CachedCustomView(
                name=item["name"],
                dataset_id=dataset_id,
                source=item["source"],
                matrix=mat,
                description=item["description"],
                saved_to_disk=True,
                config=item.get("config", {}),
            )
    with _CACHE_LOCK:
        _CUSTOM_VIEWS[dataset_id].update(loaded)


def list_custom_views(dataset_id: str) -> list[CustomViewInfo]:
    _ensure_saved_views_loaded(dataset_id)
    with _CACHE_LOCK:
        items = list(_CUSTOM_VIEWS.get(dataset_id, {}).values())
    return [
        CustomViewInfo(
            name=v.name,
            dataset_id=v.dataset_id,
            source=v.source,
            n_spots=int(v.matrix.shape[0]),
            n_features=int(v.matrix.shape[1]),
            description=v.description,
            saved_to_disk=v.saved_to_disk,
            config=v.config,
        )
        for v in items
    ]


def _molecular_matrix_no_pca(
    value: Any, max_features: int = 2000, normalization: str = "auto", is_adt: bool = False
) -> np.ndarray:
    """Filter top-variance features and scale without applying PCA/SVD."""
    from sklearn.preprocessing import StandardScaler

    x = sparse.csr_matrix(value, dtype=float) if sparse.issparse(value) else np.array(value, dtype=float, copy=True)
    if is_adt:
        arr = x.toarray() if sparse.issparse(x) else x
        if np.any(arr < 0) or not np.isfinite(arr).all():
            raise ValueError("ADT values must be finite and nonnegative for CLR normalization.")
        arr = np.log1p(arr)
        arr -= arr.mean(axis=1, keepdims=True)
        x = arr
    else:
        data = x.data if sparse.issparse(x) else x
        counts = normalization == "counts" or (normalization == "auto" and np.all(data >= 0))
        if counts:
            if np.any(data < 0):
                raise ValueError("Count normalization requires nonnegative expression.")
            total = np.asarray(x.sum(axis=1)).ravel()
            factors = 1e4 / np.maximum(total, 1)
            if sparse.issparse(x):
                x = sparse.diags(factors) @ x
                x.data = np.log1p(x.data)
            else:
                x = np.log1p(x * factors[:, None])

    if sparse.issparse(x):
        variance = np.asarray(x.power(2).mean(axis=0)).ravel() - np.asarray(x.mean(axis=0)).ravel() ** 2
    else:
        variance = x.var(axis=0)
    keep = np.flatnonzero(variance > 1e-12)
    keep = keep[np.argsort(variance[keep])[-max_features:]]
    if not len(keep):
        raise ValueError("No variable features remain after filtering.")
    x = x[:, keep]
    if sparse.issparse(x):
        x = x.toarray()
    z = StandardScaler().fit_transform(x)
    z -= z.mean(axis=0)
    return z / max(np.linalg.norm(z) / np.sqrt(len(z)), 1e-12)


def create_custom_view_sync(dataset_id: str, req: CustomViewCreateRequest) -> dict[str, Any]:
    _ensure_saved_views_loaded(dataset_id)
    ds = get_dataset(dataset_id)
    name = req.name.strip()
    if not name:
        raise ValueError("View name cannot be empty.")

    base_mat: np.ndarray | None = None
    if req.source == "rna":
        if req.reduce_pca:
            mat = molecular_view(
                ds.expression,
                dimensions=req.dimensions,
                max_features=req.max_features,
                seed=req.seed,
                normalization=req.normalization,
            )
            desc = f"RNA ({req.normalization}, top {req.max_features} var genes, {mat.shape[1]}D PCA/SVD)"
        else:
            mat = _molecular_matrix_no_pca(
                ds.expression, max_features=req.max_features, normalization=req.normalization
            )
            desc = f"RNA ({req.normalization}, top {mat.shape[1]} var genes, no PCA)"
    elif req.source == "adt":
        if "adt" not in ds.extras:
            raise ValueError(f"Dataset {dataset_id!r} does not have ADT data.")
        if req.reduce_pca:
            mat = adt_view(ds.extras["adt"], dimensions=req.dimensions, seed=req.seed)
            desc = f"ADT (CLR log1p, {mat.shape[1]}D PCA/SVD)"
        else:
            mat = _molecular_matrix_no_pca(ds.extras["adt"], max_features=req.max_features, is_adt=True)
            desc = f"ADT (CLR log1p, {mat.shape[1]} features, no PCA)"
    elif req.source == "atac":
        if "atac" not in ds.extras:
            raise ValueError(f"Dataset {dataset_id!r} does not have ATAC data.")
        if req.reduce_pca:
            mat = molecular_view(
                ds.extras["atac"],
                dimensions=req.dimensions,
                max_features=req.max_features,
                seed=req.seed,
                normalization=req.normalization,
            )
            desc = f"ATAC ({req.normalization}, top {req.max_features} peaks, {mat.shape[1]}D PCA/SVD)"
        else:
            mat = _molecular_matrix_no_pca(
                ds.extras["atac"], max_features=req.max_features, normalization=req.normalization
            )
            desc = f"ATAC ({req.normalization}, top {mat.shape[1]} var peaks, no PCA)"
    elif req.source == "image":
        if ds.image is None:
            raise ValueError(f"Dataset {dataset_id!r} does not have a tissue image.")
        if dataset_id in DATASET_CATALOG and isinstance(ds.image, Path):
            stat = ds.image.stat()
            features = _benchmark_vision_features(
                dataset_id, req.patch_radius, req.backbone, (stat.st_mtime_ns, stat.st_size)
            )
        else:
            features = _encode_tissue_view(ds, req.patch_radius, req.backbone)
        if req.reduce_pca:
            mat = molecular_view(features, dimensions=req.dimensions, seed=req.seed, normalization="none")
            desc = f"{req.backbone.upper()} patches (r={req.patch_radius}px, {mat.shape[1]}D PCA)"
        else:
            mat = np.asarray(features, dtype=float)
            if req.normalize_vector:
                mat = mat - mat.mean(axis=0)
                mat = mat / max(np.linalg.norm(mat) / np.sqrt(len(mat)), 1e-12)
            desc = f"{req.backbone.upper()} patches (r={req.patch_radius}px, {mat.shape[1]}D)"
    elif req.source == "graph":
        g_radius = req.graph_radius if req.graph_type == "radius" and req.graph_radius else None
        graph = _spatial_graph_with_beta(
            ds.coords, neighbors=req.neighbors, graph_type=req.graph_type, radius=g_radius, beta=req.beta
        )
        if req.base_view:
            with _CACHE_LOCK:
                base_entry = _CUSTOM_VIEWS.get(dataset_id, {}).get(req.base_view)
            if base_entry is None:
                raise ValueError(f"Base view {req.base_view!r} not found for coupling.")
            base_mat = base_entry.matrix
            mat = graph @ base_mat
            desc = f"Graph ({req.graph_type}, k={req.neighbors}, β={req.beta}) × {req.base_view}"
        else:
            # Graph as a view (equivalent to X = I propagated over the spatial graph)
            n_spots = len(ds.coords)
            n_comp = min(req.dimensions, n_spots - 1)
            mat = TruncatedSVD(n_components=n_comp, random_state=req.seed).fit_transform(graph)
            mat -= mat.mean(axis=0)
            mat = mat / max(np.linalg.norm(mat) / np.sqrt(len(mat)), 1e-12)
            desc = f"Graph-as-View (X=I, {req.graph_type}, k={req.neighbors}, β={req.beta}, {mat.shape[1]}D SVD)"
    else:
        raise ValueError(f"Unsupported source modality: {req.source}")

    if req.apply_graph and req.source != "graph":
        base_mat = np.ascontiguousarray(mat, dtype=np.float64)
        g_radius = req.graph_radius if req.graph_type == "radius" and req.graph_radius else None
        graph = _spatial_graph_with_beta(
            ds.coords, neighbors=req.neighbors, graph_type=req.graph_type, radius=g_radius, beta=req.beta
        )
        mat = graph @ base_mat
        desc += f" + {req.graph_type} graph (k={req.neighbors}, β={req.beta})"

    entry = CachedCustomView(
        name=name,
        dataset_id=dataset_id,
        source=req.source,
        matrix=np.ascontiguousarray(mat, dtype=np.float64),
        description=desc,
        saved_to_disk=False,
        config=req.model_dump(),
        base_matrix=base_mat,
    )
    with _CACHE_LOCK:
        _CUSTOM_VIEWS.setdefault(dataset_id, {})[name] = entry

    info = CustomViewInfo(
        name=entry.name,
        dataset_id=dataset_id,
        source=entry.source,
        n_spots=int(entry.matrix.shape[0]),
        n_features=int(entry.matrix.shape[1]),
        description=entry.description,
        saved_to_disk=False,
        config=entry.config,
    )
    return {"data": info.model_dump()}


def save_custom_views(dataset_id: str, view_name: str | None = None) -> list[CustomViewInfo]:
    _ensure_saved_views_loaded(dataset_id)
    folder = _SAVED_VIEWS_ROOT / dataset_id
    folder.mkdir(parents=True, exist_ok=True)
    with _CACHE_LOCK:
        views_map = _CUSTOM_VIEWS.get(dataset_id, {})
        if view_name is not None and view_name not in views_map:
            raise KeyError(f"View {view_name!r} not found for dataset {dataset_id!r}.")
        manifest_items = []
        for idx, v in enumerate(views_map.values()):
            should_save = v.saved_to_disk or (view_name is None) or (v.name == view_name)
            if not should_save:
                continue
            fname = f"view_{idx}_{''.join(c if c.isalnum() or c in '-_' else '_' for c in v.name)}.npy"
            if view_name is None or v.name == view_name or not (folder / fname).exists():
                np.save(folder / fname, v.matrix, allow_pickle=False)
            v.saved_to_disk = True
            manifest_items.append(
                {
                    "name": v.name,
                    "source": v.source,
                    "description": v.description,
                    "file": fname,
                    "config": v.config,
                }
            )
    (folder / "manifest.json").write_text(json.dumps({"views": manifest_items}, indent=2), encoding="utf-8")
    return list_custom_views(dataset_id)


def delete_custom_view(dataset_id: str, view_name: str) -> list[CustomViewInfo]:
    _ensure_saved_views_loaded(dataset_id)
    with _CACHE_LOCK:
        views_map = _CUSTOM_VIEWS.get(dataset_id, {})
        views_map.pop(view_name, None)
    folder = _SAVED_VIEWS_ROOT / dataset_id
    if folder.exists():
        # Re-sync disk manifest with remaining views
        save_custom_views(dataset_id)
    return list_custom_views(dataset_id)


def _prep_key(dataset_id: str, cfg: PrepareRequest) -> tuple[Any, ...]:
    return (
        dataset_id,
        cfg.dimensions,
        cfg.max_features,
        cfg.neighbors,
        cfg.graph_type,
        cfg.graph_radius if cfg.graph_type == "radius" else None,
        cfg.normalization,
        cfg.patch_radius,
        cfg.seed,
    )


def prepare_views_sync(dataset_id: str, cfg: PrepareRequest, selection: str = "all") -> dict[str, Any]:
    key = (*_prep_key(dataset_id, cfg), selection)
    with _CACHE_LOCK:
        existing = _PREP_CACHE.get(key)
    if existing is None:
        ds = get_dataset(dataset_id)
        graph_radius_val = cfg.graph_radius if cfg.graph_type == "radius" and cfg.graph_radius else None
        views, descriptions, graph = build_views(
            ds,
            selection=selection,
            dimensions=cfg.dimensions,
            neighbors=cfg.neighbors,
            seed=cfg.seed,
            normalization=cfg.normalization,
            patch_radius=cfg.patch_radius,
            max_features=cfg.max_features,
            graph_type=cfg.graph_type,
            graph_radius=graph_radius_val,
        )
        prep_id = uuid.uuid4().hex[:12]
        existing = CachedPrep(
            prep_id=prep_id,
            dataset_id=dataset_id,
            views=views,
            descriptions=descriptions,
            graph=graph,
            graph_nnz=int(graph.nnz),
            config=cfg,
        )
        with _CACHE_LOCK:
            _PREP_CACHE[key] = existing

    view_infos = [
        ViewInfo(
            name=name,
            n_spots=int(mat.shape[0]),
            n_features=int(mat.shape[1]),
            description=existing.descriptions.get(name, "Prepared representation"),
        )
        for name, mat in existing.views.items()
    ]
    payload = PreparedViewsResponse(
        prep_id=existing.prep_id,
        dataset_id=dataset_id,
        views=view_infos,
        graph_nnz=existing.graph_nnz,
        graph_type=cfg.graph_type,
        config=cfg,
    )
    return {"data": payload.model_dump()}


@threadpool_limits.wrap(limits=2)
def _compute_2d_projections(
    embedding: np.ndarray, seed: int
) -> tuple[list[list[float]], list[list[float]], list[list[float]]]:
    import umap

    z = np.asarray(embedding, dtype=float)
    n = len(z)
    if z.shape[1] >= 2:
        pca_xy = PCA(n_components=2, random_state=seed).fit_transform(z)
        init = "pca"
    else:
        pca_xy = np.column_stack([z[:, 0], np.zeros(n)])
        init = "random"
    perplexity = min(30.0, max(1.0, (n - 1) / 3.0))
    tsne_xy = TSNE(
        n_components=2,
        perplexity=perplexity,
        init=init,
        learning_rate="auto",
        random_state=seed,
    ).fit_transform(z)
    n_neighbors = min(15, max(2, n - 1))
    umap_xy = umap.UMAP(
        n_components=2, n_neighbors=n_neighbors, random_state=seed
    ).fit_transform(z)
    return (
        [[round(float(x), 4), round(float(y), 4)] for x, y in umap_xy],
        [[round(float(x), 4), round(float(y), 4)] for x, y in tsne_xy],
        [[round(float(x), 4), round(float(y), 4)] for x, y in pca_xy],
    )


def run_clustering_sync(req: ClusteringRunRequest) -> dict[str, Any]:
    ds = get_dataset(req.dataset_id)
    _ensure_saved_views_loaded(req.dataset_id)
    with _CACHE_LOCK:
        custom_map = _CUSTOM_VIEWS.get(req.dataset_id, {})

    if req.selected_views and all(v in custom_map for v in req.selected_views):
        selected_names = list(req.selected_views)
        selection = ",".join(selected_names)
        prepared_stack = {name: custom_map[name].matrix for name in selected_names}
        prepared_desc = {name: custom_map[name].description for name in selected_names}
        prepared_graph = spatial_graph(
            ds.coords,
            neighbors=req.neighbors,
            graph_type=req.graph_type,
            radius=req.graph_radius if req.graph_type == "radius" and req.graph_radius else None,
        )
    else:
        prep_seed = req.seed if req.seed is not None else 0
        prep_cfg = PrepareRequest(
            dimensions=req.dimensions,
            max_features=req.max_features,
            neighbors=req.neighbors,
            graph_type=req.graph_type,
            graph_radius=req.graph_radius,
            normalization=req.normalization,
            patch_radius=req.patch_radius,
            seed=prep_seed,
        )
        needs_image = (
            any(v in {"X2", "H2"} for v in req.selected_views)
            if req.selected_views
            else req.selection in {"all", "raw", "propagated"}
        )
        prep_selection = "all" if needs_image else "molecular"
        prepare_views_sync(req.dataset_id, prep_cfg, selection=prep_selection)
        with _CACHE_LOCK:
            prep = _PREP_CACHE[(*_prep_key(req.dataset_id, prep_cfg), prep_selection)]

        if req.selected_views:
            selected_names = [v for v in req.selected_views if v in prep.views]
            if not selected_names:
                raise ValueError("None of the selected views are available in the prepared stack.")
            selection = ",".join(selected_names)
            prepared_stack = {name: prep.views[name] for name in selected_names}
            prepared_desc = {name: prep.descriptions.get(name, "") for name in selected_names}
        else:
            selection = req.selection
            prepared_stack = prep.views
            prepared_desc = prep.descriptions
        prepared_graph = prep.graph

    n_runs = max(1, req.n_runs)
    run_seeds = [
        (req.seed + idx if req.seed is not None else secrets.randbelow(2**31 - 1))
        for idx in range(n_runs)
    ]

    all_runs: list[Run] = []
    for r_seed in run_seeds:
        all_runs.append(
            run_lmgec_pipeline(
                ds,
                k=req.k,
                selection=selection,
                dimensions=req.dimensions,
                neighbors=req.neighbors,
                temperature=req.temperature,
                max_iter=req.max_iter,
                tolerance=req.tolerance,
                seed=r_seed,
                normalization=req.normalization,
                patch_radius=req.patch_radius,
                max_features=req.max_features,
                graph_type=req.graph_type,
                graph_radius=req.graph_radius if req.graph_type == "radius" and req.graph_radius else None,
                prepared_views=prepared_stack,
                prepared_descriptions=prepared_desc,
                prepared_graph=prepared_graph,
                embedding_dim=req.embedding_dim,
            )
        )

    # Use the last run for visualization, labels, and alpha weights
    result_obj = all_runs[-1]
    last_seed = run_seeds[-1]

    # Aggregate mean +/- std across n_runs
    metric_keys = list(result_obj.report["metrics"].keys())
    agg_metrics: dict[str, float | None] = {}
    agg_std: dict[str, float | None] = {}
    for mk in metric_keys:
        vals = [r.report["metrics"].get(mk) for r in all_runs if r.report["metrics"].get(mk) is not None]
        if vals:
            arr = np.asarray(vals, dtype=float)
            agg_metrics[mk] = round(float(np.mean(arr)), 6)
            agg_std[mk] = round(float(np.std(arr)), 6) if n_runs > 1 else None
        else:
            agg_metrics[mk] = None
            agg_std[mk] = None

    total_elapsed = sum(float(r.report["elapsed_seconds"]) for r in all_runs)

    umap_xy, tsne_xy, pca_xy = _compute_2d_projections(result_obj.result.embedding, last_seed)
    raw_labels = result_obj.result.labels.astype(int)
    labels_arr, color_indices, matched_refs = _relabel_hungarian(raw_labels, ds.labels)
    unique_labels, counts = np.unique(labels_arr, return_counts=True)
    n_spots = len(labels_arr)
    cluster_sizes = [
        ClusterCount(
            cluster=int(lbl),
            count=int(cnt),
            percentage=round(float(cnt) * 100.0 / n_spots, 2),
        )
        for lbl, cnt in zip(unique_labels, counts)
    ]

    ref_labels: list[str | None] | None = (
        format_display_reference_labels(ds.labels) if ds.labels is not None else None
    )

    result_id = f"{req.dataset_id}_{uuid.uuid4().hex[:8]}"
    meta = DATASET_CATALOG.get(req.dataset_id, {})
    title = f"{meta.get('title', req.dataset_id)} · {', '.join(result_obj.report['views'])}"

    response = ClusteringResultResponse(
        result_id=result_id,
        dataset_id=req.dataset_id,
        title=title,
        is_precomputed=False,
        k=int(result_obj.report["k"]),
        n_runs=n_runs,
        n_spots=n_spots,
        seed=int(last_seed),
        views=list(result_obj.report["views"]),
        view_descriptions=dict(result_obj.report["view_descriptions"]),
        weights={k_v: round(float(v), 6) for k_v, v in result_obj.report["weights"].items()},
        metrics=agg_metrics,
        metrics_std=agg_std,
        reference_labels_available=bool(result_obj.report["reference_labels_available"]),
        reference_annotation=result_obj.report["reference_annotation"],
        embedding_nature=result_obj.report["embedding_nature"],
        config={**result_obj.report["config"], "embedding_dim": req.embedding_dim or (req.k + 1), "n_runs": n_runs},
        logs=result_obj.report["logs"],
        cluster_sizes=cluster_sizes,
        elapsed_seconds=round(total_elapsed, 3),
        spot_ids=[str(s) for s in ds.spot_ids],
        labels=[int(x) for x in labels_arr],
        cluster_color_indices=color_indices,
        matched_reference_labels=matched_refs,
        reference_labels=ref_labels,
        spatial_coords=[[round(float(x), 3), round(float(y), 3)] for x, y in ds.coords],
        image_coords=(
            [[round(float(x), 2), round(float(y), 2)] for x, y in ds.image_coords]
            if ds.image_coords is not None
            else None
        ),
        umap_coords=umap_xy,
        tsne_coords=tsne_xy,
        pca_coords=pca_xy,
    )
    now = datetime.now(timezone.utc).isoformat()
    with _CACHE_LOCK:
        _RESULT_CACHE[result_id] = CachedResult(response=response, run_obj=result_obj, timestamp=now)
    return {"result_id": result_id, "data": {"result_id": result_id}}


def _ensure_saved_experiments_loaded() -> None:
    global _EXPERIMENTS_LOADED
    if _EXPERIMENTS_LOADED:
        return
    _EXPERIMENTS_LOADED = True
    if not _SAVED_EXPERIMENTS_ROOT.exists():
        return
    for path in sorted(_SAVED_EXPERIMENTS_ROOT.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            resp = ClusteringResultResponse(**data)
            resp.saved_to_disk = True
            with _CACHE_LOCK:
                if resp.result_id not in _RESULT_CACHE:
                    _RESULT_CACHE[resp.result_id] = CachedResult(
                        response=resp,
                        run_obj=None,
                        timestamp=datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat(),
                    )
        except Exception:  # noqa: BLE001
            continue


def get_result(result_id: str) -> ClusteringResultResponse:
    _ensure_saved_experiments_loaded()
    with _CACHE_LOCK:
        item = _RESULT_CACHE.get(result_id)
    if item is not None:
        return item.response
    raise KeyError(f"Result {result_id!r} not found.")


def save_experiment(result_id: str) -> ClusteringResultResponse:
    _ensure_saved_experiments_loaded()
    with _CACHE_LOCK:
        item = _RESULT_CACHE.get(result_id)
        if item is None:
            raise KeyError(f"Result {result_id!r} not found.")
        item.response.saved_to_disk = True
        payload = item.response.model_dump_json()
    _SAVED_EXPERIMENTS_ROOT.mkdir(parents=True, exist_ok=True)
    (_SAVED_EXPERIMENTS_ROOT / f"{result_id}.json").write_text(payload, encoding="utf-8")
    return item.response


def delete_experiment(result_id: str) -> list[ExperimentSummary]:
    _ensure_saved_experiments_loaded()
    with _CACHE_LOCK:
        _RESULT_CACHE.pop(result_id, None)
    disk_path = _SAVED_EXPERIMENTS_ROOT / f"{result_id}.json"
    if disk_path.exists():
        disk_path.unlink()
    return list_experiments()


def export_result_bytes(result_id: str, fmt: str) -> tuple[bytes, str, str]:
    with _CACHE_LOCK:
        item = _RESULT_CACHE.get(result_id)
    if item is None or item.run_obj is None:
        res = get_result(result_id)
        if fmt == "csv":
            csv_text = "spot_id,cluster\n" + "\n".join(
                f"{sid},{lbl}" for sid, lbl in zip(res.spot_ids, res.labels)
            )
            return csv_text.encode("utf-8"), "text/csv", f"{result_id}_clusters.csv"
        raise KeyError("MAT export is available for live runs computed in this session.")
    ds = get_dataset(item.response.dataset_id)
    if fmt == "csv":
        csv_text = "spot_id,cluster\n" + "\n".join(
            f"{sid},{lbl}" for sid, lbl in zip(ds.spot_ids, item.run_obj.result.labels)
        )
        return csv_text.encode("utf-8"), "text/csv", f"{result_id}_clusters.csv"
    if fmt == "mat":
        buf = BytesIO()
        write_mat(buf, item.run_obj, ds)
        return buf.getvalue(), "application/octet-stream", f"{result_id}_lmgec.mat"
    raise ValueError(f"Unsupported export format: {fmt}")


def list_experiments() -> list[ExperimentSummary]:
    _ensure_saved_experiments_loaded()
    experiments: list[ExperimentSummary] = []
    with _CACHE_LOCK:
        for rid, item in reversed(list(_RESULT_CACHE.items())):
            r = item.response
            experiments.append(
                ExperimentSummary(
                    result_id=rid,
                    dataset_id=r.dataset_id,
                    title=r.title,
                    is_precomputed=r.is_precomputed,
                    saved_to_disk=r.saved_to_disk,
                    selection=",".join(r.views),
                    views=r.views,
                    k=r.k,
                    n_spots=r.n_spots,
                    metrics=r.metrics,
                    weights=r.weights,
                    elapsed_seconds=r.elapsed_seconds,
                    timestamp=item.timestamp,
                )
            )
    return experiments


def compute_elbow_sync(req: ElbowRequest) -> dict[str, Any]:
    ds = get_dataset(req.dataset_id)
    _ensure_saved_views_loaded(req.dataset_id)
    with _CACHE_LOCK:
        custom_map = _CUSTOM_VIEWS.get(req.dataset_id, {})

    use_custom = bool(req.selected_views and all(v in custom_map for v in req.selected_views))
    prepared_stack = (
        {name: custom_map[name].matrix for name in req.selected_views}
        if use_custom and req.selected_views
        else None
    )
    prepared_desc = (
        {name: custom_map[name].description for name in req.selected_views}
        if use_custom and req.selected_views
        else None
    )
    graph = spatial_graph(ds.coords, neighbors=6, graph_type="knn")

    x_fallback = (
        None
        if use_custom
        else molecular_view(
            ds.expression,
            dimensions=req.dimensions,
            max_features=req.max_features,
            seed=req.seed,
            normalization=req.normalization,
        )
    )
    upper = min(req.max_k, len(ds.coords) - 1)
    lower = max(2, min(req.min_k, upper))
    ks = list(range(lower, upper + 1))

    inertias: list[float] = []
    silhouettes: list[float | None] = []
    spatial_coherences: list[float | None] = []
    nmis: list[float | None] = []
    aris: list[float | None] = []

    for k0 in ks:
        if use_custom and prepared_stack:
            res = run_lmgec_pipeline(
                ds,
                k=k0,
                selection=",".join(req.selected_views or []),
                max_iter=15,
                seed=req.seed,
                prepared_views=prepared_stack,
                prepared_descriptions=prepared_desc,
                prepared_graph=graph,
            )
            z = res.result.embedding
            lbls = res.result.labels
            centroids = res.result.centroids
            inertia = float(np.sum((z - centroids[lbls]) ** 2))
            metrics_dict = res.report["metrics"]
        else:
            assert x_fallback is not None
            km = KMeans(k0, n_init=5, random_state=req.seed).fit(x_fallback)
            inertia = float(km.inertia_)
            metrics_dict = evaluate(x_fallback, km.labels_, graph, ds.labels, req.seed)

        inertias.append(round(inertia, 2))
        silhouettes.append(
            None if metrics_dict.get("silhouette") is None else round(float(metrics_dict["silhouette"]), 4)
        )
        spatial_coherences.append(
            None
            if metrics_dict.get("spatial_neighbor_coherence") is None
            else round(float(metrics_dict["spatial_neighbor_coherence"]), 4)
        )
        nmis.append(None if metrics_dict.get("nmi") is None else round(float(metrics_dict["nmi"]), 4))
        aris.append(None if metrics_dict.get("ari") is None else round(float(metrics_dict["ari"]), 4))

    return {
        "data": {
            "dataset_id": req.dataset_id,
            "ks": ks,
            "inertias": inertias,
            "silhouettes": silhouettes,
            "spatial_coherences": spatial_coherences,
            "nmis": nmis,
            "aris": aris,
            "has_reference": ds.labels is not None and any(v is not None for v in nmis),
        }
    }


def run_optuna_sync(req: OptunaRequest) -> dict[str, Any]:
    import optuna

    ds = get_dataset(req.dataset_id)
    _ensure_saved_views_loaded(req.dataset_id)
    with _CACHE_LOCK:
        custom_map = _CUSTOM_VIEWS.get(req.dataset_id, {})

    use_custom = bool(req.selected_views and all(v in custom_map for v in req.selected_views))
    prepared_stack = (
        {name: custom_map[name].matrix for name in req.selected_views}
        if use_custom and req.selected_views
        else None
    )
    prepared_desc = (
        {name: custom_map[name].description for name in req.selected_views}
        if use_custom and req.selected_views
        else None
    )
    prepared_graph = (
        spatial_graph(ds.coords, neighbors=6, graph_type=req.graph_type)
        if use_custom
        else None
    )
    min_view_dim = (
        min(int(m.shape[1]) for m in prepared_stack.values())
        if prepared_stack
        else req.dimensions
    )

    direction = "minimize" if req.metric == "davies_bouldin" else "maximize"
    study = optuna.create_study(
        direction=direction,
        sampler=optuna.samplers.TPESampler(seed=req.seed),
        pruner=optuna.pruners.MedianPruner(),
    )

    def objective(trial: optuna.Trial) -> float:
        if req.search_k:
            hi_k = min(req.max_k, len(ds.coords) - 1)
            lo_k = max(2, min(req.min_k, hi_k))
            trial_k = trial.suggest_int("k", lo_k, hi_k)
        else:
            trial_k = min(req.k, len(ds.coords) - 1)
        trial_temperature = trial.suggest_float("temperature", 1.0, 30.0, log=True)
        max_p = max(2, min(trial_k + 12, min_view_dim, len(ds.coords) - 1))
        trial_p = trial.suggest_int("embedding_dim", 2, max_p)
        trial_max_iter = trial.suggest_int("max_iter", 10, 60, step=10)
        trial_res = run_lmgec_pipeline(
            ds,
            k=trial_k,
            selection=",".join(req.selected_views) if use_custom and req.selected_views else req.selection,
            dimensions=req.dimensions,
            neighbors=6,
            max_iter=trial_max_iter,
            tolerance=1e-6,
            temperature=trial_temperature,
            seed=req.seed,
            normalization=req.normalization,
            patch_radius=req.patch_radius,
            max_features=req.max_features,
            graph_type=req.graph_type,
            prepared_views=prepared_stack,
            prepared_descriptions=prepared_desc,
            prepared_graph=prepared_graph,
            embedding_dim=trial_p,
        )
        val = trial_res.report["metrics"].get(req.metric)
        if val is None or not np.isfinite(val):
            raise optuna.TrialPruned()
        return float(val)

    study.optimize(objective, n_trials=req.n_trials, show_progress_bar=False)
    trials_history = [
        {
            "trial": t.number + 1,
            "value": round(float(t.value), 6) if t.value is not None else None,
            "params": t.params,
        }
        for t in study.trials
        if t.value is not None
    ]
    best_k = int(study.best_params.get("k", req.k))
    return {
        "data": {
            "dataset_id": req.dataset_id,
            "k": best_k,
            "search_k": req.search_k,
            "metric": req.metric,
            "best_value": round(float(study.best_value), 6),
            "best_params": {**study.best_params, "k": best_k},
            "n_trials": req.n_trials,
            "trials": trials_history,
        }
    }
