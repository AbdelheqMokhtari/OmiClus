"""Shared CLI/app orchestration and validated MAT persistence."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import time
import numpy as np
import torch
from scipy import sparse
from scipy.io import savemat, loadmat
from sklearn.cluster import KMeans
from threadpoolctl import threadpool_limits
from .data import strings, matrix
from .lmgec_torch import lmgec, LMGECResult
from .metrics import EXTERNAL_METRICS, evaluate
from .views import build_views, spatial_graph
from .labels import reference_summary, reference_mask


def fingerprint(dataset):
    digest = hashlib.sha256()
    digest.update(dataset.name.encode())
    digest.update(json.dumps(dataset.spot_ids.tolist()).encode())
    digest.update(np.ascontiguousarray(dataset.coords).tobytes())
    for value in [dataset.expression, *dataset.extras.values()]:
        if sparse.issparse(value):
            value = value.tocsr(copy=True)
            value.sort_indices()
            for part in (value.data, value.indices, value.indptr):
                digest.update(part.tobytes())
        else:
            digest.update(np.ascontiguousarray(value).tobytes())
    return digest.hexdigest()


def read_artifact(path, dataset):
    if hasattr(path, "seek"):
        path.seek(0)
    payload = loadmat(path)
    if "metadata_json" not in payload:
        raise ValueError("Use a MAT artifact exported by this application (metadata_json missing).")
    metadata = json.loads(str(payload["metadata_json"].item()))
    if metadata.get("fingerprint") != fingerprint(dataset):
        raise ValueError("Precomputed artifact belongs to different data or spot order.")
    return payload, metadata


@dataclass
class Run:
    result: LMGECResult
    views: dict
    report: dict


@threadpool_limits.wrap(limits=2)
def run(dataset, k=5, selection="molecular", dimensions=32, neighbors=6,
        temperature=10.0, max_iter=30, tolerance=1e-6, seed=0,
        precomputed_views=None, precomputed_embedding=None, normalization="auto", patch_radius=32,
        max_features=2000, graph_type="knn", graph_radius=None,
        prepared_views=None, prepared_descriptions=None, prepared_graph=None, embedding_dim=None):
    started = time.perf_counter()
    dataset.validate()
    if not 2 <= k < len(dataset.coords):
        raise ValueError("K must be at least 2 and smaller than the number of spots.")
    if precomputed_views is not None and precomputed_embedding is not None:
        raise ValueError("Choose precomputed views or a precomputed embedding, not both.")
    torch.set_num_threads(2)
    graph = prepared_graph if prepared_graph is not None else spatial_graph(dataset.coords, neighbors, graph_type=graph_type, radius=graph_radius)
    provenance = None
    if precomputed_embedding is not None:
        payload, provenance = read_artifact(precomputed_embedding, dataset)
        if "embedding" not in payload:
            raise ValueError("Artifact does not contain an embedding.")
        z = matrix(payload["embedding"], "Embedding")
        if len(z) != len(dataset.coords) or len(np.unique(z, axis=0)) < k:
            raise ValueError("Embedding must match spot count and contain at least K distinct rows.")
        km = KMeans(k, n_init=10, random_state=seed).fit(z)
        result = LMGECResult(km.labels_, z, km.cluster_centers_, np.array([]), [])
        views, descriptions = {}, provenance.get("view_descriptions", {})
        nature = "KMeans reclustering of a saved LMGEC consensus embedding; no new LMGEC optimization. " + provenance.get("embedding_nature", "")
    else:
        if precomputed_views is not None:
            payload, provenance = read_artifact(precomputed_views, dataset)
            names = provenance.get("views", [])
            if selection not in {"molecular", "all", "raw", "propagated"}:
                names = [name.strip() for name in selection.split(",")]
            elif selection == "raw":
                names = [name for name in names if name.startswith("X")]
            elif selection == "propagated":
                names = [name for name in names if name.startswith("H")]
            elif selection == "molecular":
                names = [name for name in names if name not in {"X2", "H2"}]
            if not names or any(name not in provenance.get("views", []) for name in names):
                raise ValueError("Selected views are not present in the artifact.")
            views = {name: matrix(payload[name], name) for name in names}
            if any(value.shape[0] != len(dataset.coords) for value in views.values()):
                raise ValueError("Precomputed view rows must match the dataset.")
            descriptions = {name: provenance["view_descriptions"][name] for name in names}
        elif prepared_views is not None:
            requested = [name.strip() for name in selection.split(",")] if selection not in {"all", "molecular", "raw", "propagated"} else list(prepared_views)
            if selection == "raw":
                requested = [name for name in prepared_views if name.startswith("X")]
            elif selection == "propagated":
                requested = [name for name in prepared_views if name.startswith("H")]
            elif selection == "molecular":
                requested = [name for name in prepared_views if name not in {"X2", "H2"}]
            if not requested or any(name not in prepared_views for name in requested):
                raise ValueError("Selected representations are not available in the prepared view stack.")
            views = {name: prepared_views[name] for name in requested}
            descriptions = {name: (prepared_descriptions or {}).get(name, "Prepared representation") for name in requested}
        else:
            views, descriptions, graph = build_views(dataset, selection, dimensions, neighbors, seed, normalization,
                                                     patch_radius, max_features, graph_type, graph_radius)
        result = lmgec(list(views.values()), k, m=embedding_dim, temperature=temperature, max_iter=max_iter, tolerance=tolerance, seed=seed)
        nature = "Weighted consensus of orthogonal linear projections of " + ", ".join(views) + "; learned by alternating LMGEC clustering updates. Coordinates define graph neighbors; they are not expression features."
    evaluated_metrics = evaluate(result.embedding, result.labels, graph, dataset.labels, seed)
    consistency_reports = {}
    for reference_name, reference_labels in dataset.evaluation_references.items():
        consistency_reports[reference_name] = evaluate(result.embedding, result.labels, graph, reference_labels, seed)
    if consistency_reports:
        for metric_name in EXTERNAL_METRICS:
            values = [report[metric_name] for report in consistency_reports.values() if report[metric_name] is not None]
            if values:
                evaluated_metrics[metric_name] = float(np.mean(values))
                for reference_name, consistency in consistency_reports.items():
                    evaluated_metrics[f"{reference_name}_{metric_name}"] = consistency[metric_name]
    report = {
        "dataset": dataset.name, "fingerprint": fingerprint(dataset), "n_spots": len(dataset.coords),
        "k": k, "seed": seed, "views": list(views), "view_descriptions": descriptions,
        "embedding_nature": nature, "embedding_shape": list(result.embedding.shape),
        "weights": dict(zip(views, result.weights.tolist())), "logs": result.logs,
        "metrics": evaluated_metrics,
        "reference_labels_available": reference_summary(dataset)["external_metrics_available"],
        "reference_annotation": reference_summary(dataset),
        "config": {"selection": selection, "dimensions": dimensions, "neighbors": neighbors,
                   "temperature": temperature, "max_iter": max_iter, "tolerance": tolerance,
                   "normalization": normalization, "patch_radius": patch_radius, "max_features": max_features,
                   "graph_type": graph_type, "graph_radius": graph_radius},
        "elapsed_seconds": time.perf_counter() - started,
    }
    if consistency_reports:
        report["evaluation_references"] = {
            name: {key: value for key, value in values.items() if key in EXTERNAL_METRICS}
            for name, values in consistency_reports.items()
        }
    if provenance is not None:
        report["source_config"] = provenance.get("config", {})
    return Run(result, views, report)


def write_mat(destination, run, dataset):
    reference = {} if dataset.labels is None else {"reference_labels": dataset.labels.astype(object),
                                                   "reference_mask": reference_mask(dataset.labels)}
    savemat(destination, {**run.views, **reference, "embedding": run.result.embedding,
                         "cluster_labels": run.result.labels, "spatial_coords": dataset.coords,
                         "spot_ids": dataset.spot_ids.astype(object),
                         "metadata_json": json.dumps(run.report, allow_nan=False)}, do_compression=True)


def save_run(run, dataset, output_dir):
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    write_mat(folder / f"{dataset.name}_views_embeddings.mat", run, dataset)
    report_path = folder / "benchmark_results.json"
    reports = json.loads(report_path.read_text()) if report_path.exists() else {}
    reports[dataset.name] = run.report
    temporary = report_path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(reports, indent=2, allow_nan=False) + "\n")
    temporary.replace(report_path)
    np.savetxt(folder / f"{dataset.name}_clusters.csv", np.column_stack((dataset.spot_ids, run.result.labels)),
               fmt="%s", delimiter=",", header="spot_id,cluster", comments="")
