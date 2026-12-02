"""PyTorch port of Fettal, Labiod & Nadif (WSDM 2023), doi:10.1145/3539597.3570367.

Alternating orthogonal projections, assignments and centroid updates; no neural
network training. Changes from the supplied reference are documented in docs.
"""
from dataclasses import dataclass
import numpy as np
import torch
from sklearn.cluster import KMeans
from sklearn.utils.extmath import randomized_svd
from threadpoolctl import threadpool_limits


@dataclass
class LMGECResult:
    labels: np.ndarray
    embedding: np.ndarray
    centroids: np.ndarray
    weights: np.ndarray
    logs: list


def update_rule_W(x, f, g):
    u, _, vh = torch.linalg.svd(x.T @ f[g], full_matrices=False)
    return u @ vh


def update_rule_F(z, g, k):
    sums = torch.zeros((k, z.shape[1]), dtype=z.dtype, device=z.device)
    sums.index_add_(0, g, z)
    return sums / torch.bincount(g, minlength=k).clamp_min(1)[:, None]


def update_rule_G(z, f):
    return torch.cdist(z, f).argmin(dim=1)


def _repair_empty(g, z, f, k):
    """Move the worst represented eligible point from a non-singleton cluster."""
    counts = torch.bincount(g, minlength=k)
    distances = ((z - f[g]) ** 2).sum(dim=1)
    for missing in torch.where(counts == 0)[0]:
        eligible = counts[g] > 1
        index = distances.masked_fill(~eligible, -torch.inf).argmax()
        counts[g[index]] -= 1
        g[index] = missing
        counts[missing] += 1
    return g


@threadpool_limits.wrap(limits=2)
@torch.no_grad()
def lmgec(views, k, m=None, temperature=10.0, max_iter=30, tolerance=1e-6, seed=0):
    if not views:
        raise ValueError("Select at least one view.")
    # MAT readers return Fortran-order arrays; canonicalize layout so LAPACK
    # chooses the same basis for rank-deficient updates after a round trip.
    arrays = [np.ascontiguousarray(x, dtype=np.float64) for x in views]
    n = arrays[0].shape[0]
    if any(x.ndim != 2 or x.shape[0] != n or x.shape[1] < 1 or not np.isfinite(x).all() for x in arrays):
        raise ValueError("Views must be finite N × features matrices with aligned rows.")
    if not 2 <= k < n:
        raise ValueError("K must be at least 2 and smaller than the number of spots.")
    if temperature <= 0 or not np.isfinite(temperature) or max_iter < 1 or tolerance < 0 or not np.isfinite(tolerance):
        raise ValueError("Use a finite positive temperature, positive iteration count and nonnegative tolerance.")
    m = min(m if m is not None else k + 1, n - 1, *(x.shape[1] for x in arrays))
    if m < 1:
        raise ValueError("Embedding dimension must be positive.")
    xs = [torch.from_numpy(x) for x in arrays]
    projections, inertias = [], []
    for x in arrays:
        _, _, vh = randomized_svd(x, n_components=m, random_state=seed)
        z = x @ vh.T
        km = KMeans(k, n_init=10, random_state=seed).fit(z)
        projections.append(torch.from_numpy(z))
        inertias.append(np.linalg.norm(z - km.cluster_centers_[km.labels_]))
    # Equivalent normalized exponential weights, stable even at low temperature.
    weights = torch.softmax(-torch.tensor(inertias, dtype=torch.float64) / temperature, dim=0)
    z = sum(w * p for w, p in zip(weights, projections))
    if len(np.unique(z.numpy(), axis=0)) < k:
        raise ValueError("Fewer distinct embedded spots than K; reduce K or check the input views.")
    km = KMeans(k, n_init=10, random_state=seed).fit(z.numpy())
    g, f = torch.from_numpy(km.labels_.astype(np.int64)), torch.from_numpy(km.cluster_centers_)
    logs, previous = [], None
    for iteration in range(max_iter):
        ws = [update_rule_W(x, f, g) for x in xs]
        z = sum(w * (x @ projection) for w, x, projection in zip(weights, xs, ws))
        old_g = g.clone()
        g = _repair_empty(update_rule_G(z, f), z, f, k)
        f = update_rule_F(z, g, k)
        loss = float(sum(w * torch.linalg.vector_norm(x - f[g] @ projection.T) for w, x, projection in zip(weights, xs, ws)))
        delta = None if previous is None else abs(previous - loss) / max(abs(previous), 1.0)
        logs.append({"iteration": iteration + 1, "loss": loss, "changed_assignments": int((old_g != g).sum()), "relative_loss_change": delta})
        if delta is not None and delta <= tolerance:
            break
        previous = loss
    return LMGECResult(g.numpy(), z.numpy(), f.numpy(), weights.numpy(), logs)
