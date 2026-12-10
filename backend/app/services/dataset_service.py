"""Dataset loading, caching, metadata inspection, and spot-level biomedical queries."""
from functools import lru_cache
from io import BytesIO
import json
from pathlib import Path
from threading import Lock
from typing import Any

import numpy as np
from PIL import Image
from scipy import sparse
from scipy.io import loadmat, whosmat

from src.data import DEFAULT_DATA_ROOT, EXTRA_OMICS_KEYS, Dataset, find_tissue_image, load_dataset, load_matrix
from src.labels import reference_mask, reference_summary
from backend.app.schemas.models import (
    DatasetDetail,
    DatasetSummary,
    DomainCount,
    FeatureEntry,
    ModalityInfo,
    ReferencePreview,
    SampleDetail,
    SampleListItem,
    SamplesPage,
)

DATASET_CATALOG: dict[str, dict[str, Any]] = {
    "hln": {
        "title": "Human Lymph Node (A1)",
        "tissue": "Human Lymph Node",
        "technology": "10x Visium CytAssist (RNA + ADT + H&E)",
        "description": "Spatial transcriptomics and 31-plex surface protein (ADT) profiling of Human Lymph Node A1 with matched CytAssist H&E histology.",
        "default_k": 10,
        "paper_reference": "SpatialGlue (Long et al., Nature Methods 2024); GEO GSE263617",
    },
    "mouse_brain": {
        "title": "Mouse Brain (DBiT-seq)",
        "tissue": "Mouse Brain",
        "technology": "DBiT-seq Spatial RNA + ATAC + Brightfield",
        "description": "High-resolution spatial co-profiling of gene expression and chromatin accessibility (ATAC) in mouse brain tissue with brightfield microscopy.",
        "default_k": 14,
        "paper_reference": "GEO GSE205055 / GSM6753043; PRAGA / CRCT Benchmark",
    },
    "spots_spleen": {
        "title": "Mouse Spleen (SPOTS)",
        "tissue": "Mouse Spleen",
        "technology": "SPOTS Spatial RNA + ADT + H&E",
        "description": "Spatial proteogenomic profiling of mouse spleen replicate 1 combining whole-transcriptome RNA, 21 ADT proteins, and 10x Visium H&E.",
        "default_k": 5,
        "paper_reference": "Ben-Chetrit et al. (SPOTS); GEO GSE198353",
    },
    "stereo_cite_seq_thymus": {
        "title": "Mouse Thymus (Stereo-CITE-seq)",
        "tissue": "Mouse Thymus",
        "technology": "Stereo-CITE-seq Spatial RNA + ADT",
        "description": "Sub-cellular spatial multi-omics profiling of mouse thymus combining 23,622 transcripts and 51 surface proteins on a Stereo-seq DNB array.",
        "default_k": 8,
        "paper_reference": "Liao et al. 2023 (Stereo-CITE-seq); SpatialGlue Dataset3",
    },
    "simulation": {
        "title": "SpatialGlue Simulation 1",
        "tissue": "Synthetic Spatial Multi-Omics",
        "technology": "Simulated RNA + ADT + ATAC (5 Domains)",
        "description": "Controlled spatial multi-omics benchmark with 1,296 spots, 5 ground-truth spatial domains, and aligned RNA, ADT, and ATAC modalities.",
        "default_k": 5,
        "paper_reference": "SpatialGlue Dataset13_Simulation1; PRAGA Simulation",
    },
}


_CUSTOM_DATASETS: dict[str, Dataset] = {}
_CUSTOM_META: dict[str, dict[str, Any]] = {}
_CUSTOM_IMAGE_BYTES: dict[str, bytes] = {}
_BENCHMARK_LOAD_LOCKS = {dataset_id: Lock() for dataset_id in DATASET_CATALOG}


def register_custom_dataset(
    name: str,
    expression_bytes: bytes,
    expression_filename: str,
    coords_bytes: bytes,
    coords_filename: str,
    image_bytes: bytes | None = None,
    image_scale: float = 1.0,
) -> DatasetSummary:
    clean_id = "custom_" + "".join(c if c.isalnum() or c in "-_" else "_" for c in name.strip().lower()).strip("_")
    if not clean_id or clean_id == "custom":
        clean_id = f"custom_{len(_CUSTOM_DATASETS) + 1}"

    expr_buf = BytesIO(expression_bytes)
    expr_buf.name = expression_filename
    coords_buf = BytesIO(coords_bytes)
    coords_buf.name = coords_filename
    img_buf = BytesIO(image_bytes) if image_bytes is not None else None

    ds = Dataset(
        name=clean_id,
        expression=load_matrix(expr_buf, "expression"),
        coords=load_matrix(coords_buf, "coords"),
        image=img_buf,
        image_scale=image_scale,
    ).validate()

    _CUSTOM_DATASETS[clean_id] = ds
    if image_bytes is not None:
        _CUSTOM_IMAGE_BYTES[clean_id] = image_bytes
    _CUSTOM_META[clean_id] = {
        "title": name.strip() or clean_id,
        "tissue": "Custom Uploaded Tissue",
        "technology": "User Upload (.mat / .csv / .npy)",
        "description": f"Custom uploaded dataset ({len(ds.coords):,} spots × {ds.expression.shape[1]:,} features).",
        "default_k": 5,
        "paper_reference": "User-supplied data",
    }
    return _build_summary(clean_id, ds, _CUSTOM_META[clean_id], {})


@lru_cache(maxsize=8)
def _load_benchmark(dataset_id: str) -> Dataset:
    return load_dataset(dataset_id)


def get_dataset(dataset_id: str) -> Dataset:
    if dataset_id in _CUSTOM_DATASETS:
        return _CUSTOM_DATASETS[dataset_id]
    if dataset_id not in DATASET_CATALOG:
        raise KeyError(f"Unknown dataset {dataset_id!r}")
    # Detail and sample requests arrive together when opening the explorer.
    with _BENCHMARK_LOAD_LOCKS[dataset_id]:
        return _load_benchmark(dataset_id)


@lru_cache(maxsize=8)
def _load_dataset_info_json(dataset_id: str) -> dict[str, Any]:
    path = Path(DEFAULT_DATA_ROOT) / dataset_id / "dataset_info.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


@lru_cache(maxsize=8)
def _load_feature_names(dataset_id: str) -> dict[str, list[str]]:
    """Extract gene/protein/peak names from MAT files if present, else generate indexed names."""
    folder = Path(DEFAULT_DATA_ROOT) / dataset_id
    mol_path = folder / "modality_1_gene_expression/gene_expression.mat"
    names: dict[str, list[str]] = {}
    if not mol_path.exists():
        return names
    feature_fields = (
        ("gene_expression", ("gene_names", "genes", "var_names", "rna_names")),
        ("adt", ("adt_names", "protein_names", "antibody_names")),
        ("atac", ("atac_names", "peak_names", "peaks")),
    )
    variables = {name for name, _, _ in whosmat(mol_path)}
    fields = {
        key: next((candidate for candidate in candidates if candidate in variables), None)
        for key, candidates in feature_fields
        if key in variables
    }
    selected = [field for field in fields.values() if field is not None]
    if selected:
        mat = loadmat(mol_path, variable_names=selected)
        for key, field in fields.items():
            if field is not None:
                arr = np.asarray(mat[field]).reshape(-1)
                names[key] = [str(np.asarray(x).reshape(-1)[0]) for x in arr]
    return names


def _image_dimensions(image) -> tuple[int, int] | None:
    if image is None:
        return None
    with Image.open(image) as img:
        return img.size


def _build_modalities(rna_shape, extra_shapes, image_dimensions, info: dict[str, Any]) -> list[ModalityInfo]:
    n_spots, n_genes = rna_shape
    modalities = [
        ModalityInfo(
            key="rna",
            label="Gene Expression (RNA)",
            kind="rna",
            shape=list(rna_shape),
            description=f"{n_spots:,} spots × {n_genes:,} genes",
        )
    ]
    for extra_key, shape in extra_shapes.items():
        kind = "adt" if extra_key in {"adt", "protein"} else "atac"
        label = "Surface Protein (ADT)" if kind == "adt" else "Chromatin Accessibility (ATAC)"
        modalities.append(
            ModalityInfo(
                key=extra_key,
                label=label,
                kind=kind,
                shape=list(shape),
                description=f"{shape[0]:,} spots × {shape[1]:,} features",
            )
        )
    if image_dimensions is not None:
        w, h = image_dimensions
        modalities.append(
            ModalityInfo(
                key="image",
                label="Tissue Microscopy",
                kind="image",
                shape=[h, w, 3],
                description=info.get("image", {}).get("kind", f"{w} × {h} px tissue image"),
            )
        )
    modalities.append(
        ModalityInfo(
            key="spatial",
            label="Spatial Coordinates",
            kind="spatial",
            shape=[n_spots, 2],
            description=f"{n_spots:,} × 2 (x, y) spot coordinates",
        )
    )
    return modalities


def _make_summary(
    dataset_id, meta, info, rna_shape, extra_shapes, image_dimensions, has_reference, n_classes
) -> DatasetSummary:
    return DatasetSummary(
        id=dataset_id,
        title=meta["title"],
        tissue=meta["tissue"],
        technology=meta["technology"],
        description=meta["description"],
        n_spots=rna_shape[0],
        n_rna_features=rna_shape[1],
        extra_omics=list(extra_shapes),
        has_image=image_dimensions is not None,
        image_kind=info.get("image", {}).get("kind") if image_dimensions is not None else None,
        has_reference_labels=has_reference,
        n_reference_classes=n_classes,
        default_k=meta["default_k"],
        modalities=_build_modalities(rna_shape, extra_shapes, image_dimensions, info),
        paper_reference=meta.get("paper_reference"),
    )


def _build_summary(dataset_id, ds, meta, info) -> DatasetSummary:
    ref = reference_summary(ds)
    return _make_summary(
        dataset_id, meta, info, ds.expression.shape, {key: mat.shape for key, mat in ds.extras.items()},
        _image_dimensions(ds.image), bool(ref["external_metrics_available"]), int(ref["n_reference_classes"]),
    )


@lru_cache(maxsize=len(DATASET_CATALOG))
def _benchmark_summary(dataset_id: str) -> DatasetSummary:
    folder = Path(DEFAULT_DATA_ROOT) / dataset_id
    meta = DATASET_CATALOG[dataset_id]
    info = _load_dataset_info_json(dataset_id)
    labels = info.get("labels", {})
    if "available" not in labels or "n_classes" not in labels:
        return _build_summary(dataset_id, get_dataset(dataset_id), meta, info)

    # MAT headers contain shapes without allocating or decoding the matrices.
    shapes = {name: shape for name, shape, _ in whosmat(folder / "modality_1_gene_expression/gene_expression.mat")}
    extras = {key: shapes[key] for key in EXTRA_OMICS_KEYS if key in shapes}
    n_classes = int(labels["n_classes"])
    return _make_summary(
        dataset_id, meta, info, shapes["gene_expression"], extras, _image_dimensions(find_tissue_image(folder)),
        bool(labels["available"] and n_classes >= 2), n_classes,
    )


def list_datasets() -> list[DatasetSummary]:
    summaries: list[DatasetSummary] = []
    for dataset_id in DATASET_CATALOG:
        folder = Path(DEFAULT_DATA_ROOT) / dataset_id
        if not folder.exists():
            continue
        summaries.append(_benchmark_summary(dataset_id))
    for custom_id, ds in _CUSTOM_DATASETS.items():
        summaries.append(_build_summary(custom_id, ds, _CUSTOM_META[custom_id], {}))
    return summaries


def format_display_reference_labels(labels: np.ndarray | None) -> list[str | None]:
    """Return reference labels for UI display, shifting 0-based integer labels to 1-based."""
    if labels is None:
        return []
    rmask = reference_mask(labels)
    raw = [str(labels[i]) if rmask[i] else None for i in range(len(labels))]
    non_empty = [v for v in raw if v is not None]
    if not non_empty:
        return raw
    if "0" in non_empty and all(v.isdigit() for v in non_empty):
        return [str(int(v) + 1) if v is not None else None for v in raw]
    return raw


def get_dataset_detail(dataset_id: str) -> DatasetDetail:
    if dataset_id in _CUSTOM_DATASETS:
        return _build_dataset_detail(dataset_id)
    return _benchmark_detail(dataset_id)


@lru_cache(maxsize=len(DATASET_CATALOG))
def _benchmark_detail(dataset_id: str) -> DatasetDetail:
    return _build_dataset_detail(dataset_id)


def _build_dataset_detail(dataset_id: str) -> DatasetDetail:
    ds = get_dataset(dataset_id)
    meta = _CUSTOM_META.get(dataset_id) or DATASET_CATALOG[dataset_id]
    info = {} if dataset_id in _CUSTOM_META else _load_dataset_info_json(dataset_id)
    ref = reference_summary(ds)
    img_dims = _image_dimensions(ds.image)

    n = len(ds.coords)
    has_ref = bool(ref["external_metrics_available"]) and ds.labels is not None
    domain_counts: list[DomainCount] = []
    ref_labels_list: list[str | None] = [None] * n
    if has_ref and ds.labels is not None:
        ref_labels_list = format_display_reference_labels(ds.labels)
        non_empty_refs = [v for v in ref_labels_list if v is not None]
        # Sort numerically when all labels are integers so domains appear 1, 2, ..., K
        if non_empty_refs and all(v.isdigit() for v in non_empty_refs):
            unique_vals = sorted(set(non_empty_refs), key=int)
        else:
            unique_vals = sorted(set(non_empty_refs))
        counts_map = {v: 0 for v in unique_vals}
        for v in non_empty_refs:
            counts_map[v] += 1
        domain_counts = [DomainCount(label=lbl, count=counts_map[lbl]) for lbl in unique_vals]

    reference_preview = ReferencePreview(
        has_reference=has_ref,
        domain_counts=domain_counts,
        spot_ids=[str(s) for s in ds.spot_ids],
        spatial_coords=[[round(float(x), 3), round(float(y), 3)] for x, y in ds.coords],
        image_coords=(
            [[round(float(x), 2), round(float(y), 2)] for x, y in ds.image_coords]
            if ds.image_coords is not None
            else None
        ),
        reference_labels=ref_labels_list,
    )

    # Compute lightweight feature summary (row totals & quantiles) for Dataset Explorer
    expr = ds.expression
    row_sums = np.asarray(expr.sum(axis=1)).ravel()
    detected = np.asarray((expr > 0).sum(axis=1)).ravel() if sparse.issparse(expr) else np.sum(expr > 0, axis=1)
    feature_summary: dict[str, Any] = {
        "rna": {
            "mean_total": float(np.mean(row_sums)),
            "median_total": float(np.median(row_sums)),
            "mean_detected": float(np.mean(detected)),
            "total_hist": _histogram(row_sums, bins=18),
        }
    }
    for key, mat in ds.extras.items():
        r_sum = np.asarray(mat.sum(axis=1)).ravel()
        feature_summary[key] = {
            "mean_total": float(np.mean(r_sum)),
            "median_total": float(np.median(r_sum)),
            "total_hist": _histogram(r_sum, bins=18),
        }

    return DatasetDetail(
        id=dataset_id,
        title=meta["title"],
        tissue=meta["tissue"],
        technology=meta["technology"],
        description=meta["description"],
        n_spots=len(ds.coords),
        n_rna_features=ds.expression.shape[1],
        extra_omics=list(ds.extras.keys()),
        has_image=ds.image is not None,
        image_kind=info.get("image", {}).get("kind") if ds.image is not None else None,
        has_reference_labels=bool(ref["external_metrics_available"]),
        n_reference_classes=int(ref["n_reference_classes"]),
        default_k=meta["default_k"],
        modalities=_build_modalities(ds.expression.shape, {key: mat.shape for key, mat in ds.extras.items()}, img_dims, info),
        paper_reference=meta.get("paper_reference"),
        reference_annotation=ref,
        checks=info.get("checks", {}),
        image_dimensions=img_dims,
        feature_summary=feature_summary,
        reference_preview=reference_preview,
    )


def _histogram(values: np.ndarray, bins: int = 18) -> dict[str, list[float] | list[int]]:
    counts, edges = np.histogram(values, bins=bins)
    centers = ((edges[:-1] + edges[1:]) / 2.0).tolist()
    return {"centers": [round(float(c), 2) for c in centers], "counts": [int(c) for c in counts]}


def list_samples(
    dataset_id: str, offset: int = 0, limit: int = 100, search: str = ""
) -> SamplesPage:
    ds = get_dataset(dataset_id)
    n = len(ds.coords)
    mask_ref = reference_mask(ds.labels) if ds.labels is not None else np.zeros(n, dtype=bool)
    display_refs = format_display_reference_labels(ds.labels)
    indices = np.arange(n)
    if search:
        q = search.strip().lower()
        indices = np.array([i for i in indices if q in str(ds.spot_ids[i]).lower()], dtype=int)
    total = len(indices)
    page_idx = indices[offset : offset + limit]

    expr_sub = ds.expression[page_idx]
    totals = np.asarray(expr_sub.sum(axis=1)).ravel()
    detected = (
        np.asarray((expr_sub > 0).sum(axis=1)).ravel()
        if sparse.issparse(expr_sub)
        else np.sum(expr_sub > 0, axis=1)
    )
    items: list[SampleListItem] = []
    for k_pos, idx in enumerate(page_idx):
        i = int(idx)
        img_xy = ds.image_coords[i] if ds.image_coords is not None else None
        items.append(
            SampleListItem(
                index=i,
                spot_id=str(ds.spot_ids[i]),
                x=float(ds.coords[i, 0]),
                y=float(ds.coords[i, 1]),
                image_x=float(img_xy[0]) if img_xy is not None else None,
                image_y=float(img_xy[1]) if img_xy is not None else None,
                reference_label=display_refs[i] if mask_ref[i] else None,
                total_counts=float(totals[k_pos]),
                detected_genes=int(detected[k_pos]),
            )
        )
    return SamplesPage(dataset_id=dataset_id, total=total, offset=offset, limit=limit, items=items)


def _spot_index_map(dataset_id: str) -> dict[str, int]:
    ds = get_dataset(dataset_id)
    return {str(s): i for i, s in enumerate(ds.spot_ids)}


def get_sample_detail(dataset_id: str, sample_id: str) -> SampleDetail:
    ds = get_dataset(dataset_id)
    idx_map = _spot_index_map(dataset_id)
    if sample_id not in idx_map:
        raise KeyError(f"Spot {sample_id!r} not found in {dataset_id!r}")
    i = idx_map[sample_id]
    feature_names = _load_feature_names(dataset_id)

    row = ds.expression[i]
    row_dense = row.toarray().ravel() if sparse.issparse(row) else np.asarray(row, dtype=float).ravel()
    top_k = min(12, len(row_dense))
    top_idx = np.argsort(row_dense)[::-1][:top_k]
    rna_names = feature_names.get("gene_expression")
    top_rna = [
        FeatureEntry(
            feature=rna_names[j] if rna_names and j < len(rna_names) else f"Gene_{j + 1}",
            value=round(float(row_dense[j]), 4),
        )
        for j in top_idx
        if row_dense[j] > 0
    ]

    extra_profiles: dict[str, list[FeatureEntry]] = {}
    for key, mat in ds.extras.items():
        erow = mat[i]
        edense = erow.toarray().ravel() if sparse.issparse(erow) else np.asarray(erow, dtype=float).ravel()
        ek = min(12, len(edense))
        eidx = np.argsort(edense)[::-1][:ek]
        enames = feature_names.get(key)
        extra_profiles[key] = [
            FeatureEntry(
                feature=enames[j] if enames and j < len(enames) else f"{key.upper()}_{j + 1}",
                value=round(float(edense[j]), 4),
            )
            for j in eidx
        ]

    ref_label = None
    if ds.labels is not None and reference_mask(ds.labels)[i]:
        ref_label = format_display_reference_labels(ds.labels)[i]

    img_xy = ds.image_coords[i] if ds.image_coords is not None else None
    has_patch = ds.image is not None
    return SampleDetail(
        dataset_id=dataset_id,
        index=i,
        spot_id=str(ds.spot_ids[i]),
        x=float(ds.coords[i, 0]),
        y=float(ds.coords[i, 1]),
        image_x=float(img_xy[0]) if img_xy is not None else None,
        image_y=float(img_xy[1]) if img_xy is not None else None,
        reference_label=ref_label,
        has_image_patch=has_patch,
        image_patch_url=f"/api/datasets/{dataset_id}/sample-patch/{sample_id}" if has_patch else None,
        summary_stats={
            "total_rna_counts": round(float(np.sum(row_dense)), 2),
            "detected_genes": int(np.sum(row_dense > 0)),
            "max_rna_value": round(float(np.max(row_dense)), 2),
        },
        top_rna_features=top_rna,
        extra_omics_profiles=extra_profiles,
    )


def get_dataset_image_bytes(dataset_id: str, variant: str = "lowres") -> bytes:
    if dataset_id in _CUSTOM_IMAGE_BYTES:
        return _CUSTOM_IMAGE_BYTES[dataset_id]
    if dataset_id not in DATASET_CATALOG and dataset_id not in _CUSTOM_DATASETS:
        raise KeyError(f"Unknown dataset {dataset_id!r}")
    folder = Path(DEFAULT_DATA_ROOT) / dataset_id
    if variant == "overview" and (folder / "overview.png").exists():
        return (folder / "overview.png").read_bytes()
    if variant == "lowres" and (folder / "modality_2_images/lowres.png").exists():
        return (folder / "modality_2_images/lowres.png").read_bytes()
    image = find_tissue_image(folder)
    if image is not None:
        return image.read_bytes()
    if not folder.is_dir():
        # Older bundles can resolve to a legacy folder in the dataset loader.
        image = get_dataset(dataset_id).image
        if isinstance(image, Path) and image.is_file():
            return image.read_bytes()
    raise FileNotFoundError(f"No image available for dataset {dataset_id!r}")


def crop_spot_patch(dataset_id: str, sample_id: str, radius: int = 48) -> bytes:
    ds = get_dataset(dataset_id)
    if ds.image is None:
        raise FileNotFoundError(f"Dataset {dataset_id!r} has no tissue image.")
    idx_map = _spot_index_map(dataset_id)
    if sample_id not in idx_map:
        raise KeyError(f"Spot {sample_id!r} not found in {dataset_id!r}")
    i = idx_map[sample_id]
    cx, cy = (
        ds.image_coords[i]
        if ds.image_coords is not None
        else ds.coords[i] * ds.image_scale
    )
    if hasattr(ds.image, "seek"):
        ds.image.seek(0)
    with Image.open(ds.image) as tissue:
        tissue_rgb = tissue.convert("RGB")
        x0 = max(0, int(round(cx)) - radius)
        y0 = max(0, int(round(cy)) - radius)
        x1 = min(tissue_rgb.width, int(round(cx)) + radius)
        y1 = min(tissue_rgb.height, int(round(cy)) + radius)
        crop = tissue_rgb.crop((x0, y0, x1, y1)).resize((192, 192), Image.Resampling.BILINEAR)
        buf = BytesIO()
        crop.save(buf, format="PNG")
        return buf.getvalue()
