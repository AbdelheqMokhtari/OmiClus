"""Metrics with explicit definitions and undefined-case handling."""
import numpy as np
from scipy.optimize import linear_sum_assignment
from sklearn import metrics
from .labels import label_vector, reference_mask

EXTERNAL_METRICS = ("mi", "nmi", "ami", "fmi", "ari", "v_measure", "f1_macro_matched", "jaccard")


def evaluate(embedding, labels, graph, reference=None, seed=0):
    labels = np.asarray(labels)
    result = {"silhouette": None, "davies_bouldin": None, "calinski_harabasz": None,
              "spatial_neighbor_coherence": None, **{key: None for key in EXTERNAL_METRICS}}
    if 1 < len(np.unique(labels)) < len(labels):
        try:
            result["silhouette"] = float(metrics.silhouette_score(embedding, labels, sample_size=min(2000, len(labels)), random_state=seed))
        except ValueError:
            pass
        result["davies_bouldin"] = float(metrics.davies_bouldin_score(embedding, labels))
        result["calinski_harabasz"] = float(metrics.calinski_harabasz_score(embedding, labels))
    edges = graph.tocoo()
    valid = edges.row != edges.col
    if valid.any():
        result["spatial_neighbor_coherence"] = float(np.mean(labels[edges.row[valid]] == labels[edges.col[valid]]))
    if reference is not None:
        reference = label_vector(reference)
        if len(reference) != len(labels):
            raise ValueError("Reference and predicted labels must have the same number of spots.")
        annotated = reference_mask(reference)
        if annotated.sum() < 2 or len(np.unique(reference[annotated])) < 2:
            return {key: value if value is None or np.isfinite(value) else None for key, value in result.items()}
        _, truth = np.unique(reference[annotated], return_inverse=True)
        _, pred = np.unique(labels[annotated], return_inverse=True)
        contingency = metrics.cluster.contingency_matrix(truth, pred)
        rows, cols = linear_sum_assignment(-contingency)
        mapping = {int(c): int(r) for r, c in zip(rows, cols)}
        aligned = np.array([mapping.get(int(c), len(contingency) + int(c)) for c in pred])
        result.update(
            mi=float(metrics.mutual_info_score(truth, pred)),
            nmi=float(metrics.normalized_mutual_info_score(truth, pred)),
            ami=float(metrics.adjusted_mutual_info_score(truth, pred)),
            fmi=float(metrics.fowlkes_mallows_score(truth, pred)),
            ari=float(metrics.adjusted_rand_score(truth, pred)),
            v_measure=float(metrics.v_measure_score(truth, pred)),
            f1_macro_matched=float(metrics.f1_score(truth, aligned, labels=np.unique(truth), average="macro", zero_division=0)),
            jaccard=float(metrics.jaccard_score(truth, aligned, labels=np.unique(truth), average="macro", zero_division=0)),
        )
    return {key: value if value is None or np.isfinite(value) else None for key, value in result.items()}
