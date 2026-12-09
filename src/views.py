"""Sparse-aware molecular views, image patches and normalized spatial graphs."""
import numpy as np
import torch
from scipy import sparse
from sklearn.decomposition import PCA, TruncatedSVD
from sklearn.neighbors import kneighbors_graph, radius_neighbors_graph, NearestNeighbors
from scipy.spatial import Delaunay
from sklearn.preprocessing import StandardScaler
from PIL import Image
from threadpoolctl import threadpool_limits


def spatial_graph(coords, neighbors=6, graph_type="knn", radius=None, gaussian_sigma=None):
    n = len(coords)
    if neighbors < 1:
        raise ValueError("Neighbors must be positive.")
    graph_type = graph_type.lower().replace("-", "_")
    if graph_type in {"knn", "mutual_knn", "gaussian"}:
        nn = NearestNeighbors(n_neighbors=min(neighbors + 1, n)).fit(coords)
        distances, indices = nn.kneighbors(coords)
        distances, indices = distances[:, 1:], indices[:, 1:]
        rows = np.repeat(np.arange(n), indices.shape[1])
        cols = indices.ravel()
        if graph_type == "gaussian":
            sigma = float(gaussian_sigma or np.median(distances[distances > 0]) or 1.0)
            weights = np.exp(-(distances.ravel() ** 2) / (2 * sigma ** 2))
        else:
            weights = np.ones_like(distances.ravel())
        a = sparse.csr_matrix((weights, (rows, cols)), shape=(n, n))
        if graph_type == "mutual_knn":
            a = a.minimum(a.T)
        else:
            a = a.maximum(a.T)
    elif graph_type == "radius":
        if radius is None or radius <= 0:
            nn = NearestNeighbors(n_neighbors=min(neighbors + 1, n)).fit(coords)
            distances, _ = nn.kneighbors(coords)
            radius = float(np.median(distances[:, -1]))
        a = radius_neighbors_graph(coords, radius=float(radius), mode="connectivity", include_self=False)
        a = a.maximum(a.T).tocsr()
    elif graph_type in {"delaunay", "gabriel"}:
        if n < 3:
            a = sparse.csr_matrix((n, n))
        else:
            tri = Delaunay(coords)
            edges = set()
            for simplex in tri.simplices:
                for i in range(len(simplex)):
                    for j in range(i + 1, len(simplex)):
                        u, v = sorted((int(simplex[i]), int(simplex[j])))
                        edges.add((u, v))
            if graph_type == "gabriel":
                # Gabriel edges are the Delaunay edges whose diameter disk is
                # empty; this inexpensive test is adequate for spot layouts.
                keep = []
                for u, v in edges:
                    center = (coords[u] + coords[v]) / 2
                    r2 = np.sum((coords[u] - center) ** 2)
                    d2 = np.sum((coords - center) ** 2, axis=1)
                    if np.count_nonzero(d2 < r2 - 1e-12) == 0:
                        keep.append((u, v))
                edges = keep
            rows, cols = zip(*edges) if edges else ([], [])
            a = sparse.coo_matrix((np.ones(len(rows) * 2), (list(rows) + list(cols), list(cols) + list(rows))), shape=(n, n)).tocsr()
    else:
        raise ValueError("Graph type must be knn, mutual_knn, radius, gaussian, delaunay, or gabriel.")
    a.setdiag(1)
    degree = np.asarray(a.sum(axis=1)).ravel()
    d = sparse.diags(1.0 / np.sqrt(degree))
    return (d @ a @ d).tocsr()


@threadpool_limits.wrap(limits=2)
def molecular_view(value, dimensions=32, max_features=2000, seed=0, normalization="auto"):
    if dimensions < 1 or max_features < 1:
        raise ValueError("Dimensions and maximum features must be positive.")
    x = sparse.csr_matrix(value, dtype=float) if sparse.issparse(value) else np.array(value, dtype=float, copy=True)
    data = x.data if sparse.issparse(x) else x
    if normalization not in {"auto", "counts", "none"}:
        raise ValueError("Normalization must be auto, counts, or none.")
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
    x = StandardScaler(with_mean=not sparse.issparse(x)).fit_transform(x)
    dimensions = min(dimensions, x.shape[0] - 1, x.shape[1])
    if x.shape[1] == 1:
        z = x.toarray() if sparse.issparse(x) else x
    elif sparse.issparse(x):
        z = TruncatedSVD(dimensions, random_state=seed).fit_transform(x)
    else:
        z = PCA(dimensions, svd_solver="randomized", random_state=seed).fit_transform(x)
    # Equalize view energy, while retaining the geometry within each view.
    z -= z.mean(axis=0)
    return z / max(np.linalg.norm(z) / np.sqrt(len(z)), 1e-12)


def adt_view(value, dimensions=32, seed=0):
    """CLR-normalize antibody counts before the shared PCA/SVD reduction."""
    x = sparse.csr_matrix(value, dtype=float).toarray() if sparse.issparse(value) else np.asarray(value, dtype=float)
    if np.any(x < 0) or not np.isfinite(x).all():
        raise ValueError("ADT values must be finite and nonnegative for CLR normalization.")
    x = np.log1p(x)
    x -= x.mean(axis=1, keepdims=True)
    return molecular_view(x, dimensions=dimensions, seed=seed, normalization="none")


def image_view(image, coords, scale=1.0, radius=32, batch_size=32):
    from torchvision.models import resnet18, ResNet18_Weights
    if radius < 1 or batch_size < 1:
        raise ValueError("Patch radius and batch size must be positive.")
    if hasattr(image, "seek"):
        image.seek(0)
    tissue = Image.open(image).convert("RGB")
    pixels = np.asarray(coords) * scale
    inside = (pixels[:, 0] >= 0) & (pixels[:, 0] < tissue.width) & (pixels[:, 1] >= 0) & (pixels[:, 1] < tissue.height)
    if not inside.all():
        raise ValueError(f"{int((~inside).sum())} spot centers fall outside the image. Check (x, y) coordinates and image scale.")
    weights = ResNet18_Weights.DEFAULT
    try:
        model = resnet18(weights=weights)
    except Exception as exc:
        raise RuntimeError("Pretrained ResNet18 weights are unavailable. Connect once to download weights, or select molecular views.") from exc
    model.fc = torch.nn.Identity()
    model.eval()
    transform = weights.transforms()
    embeddings = []
    with torch.inference_mode():
        for start in range(0, len(pixels), batch_size):
            patches = []
            for x, y in pixels[start:start + batch_size]:
                x, y = int(round(x)), int(round(y))
                patches.append(transform(tissue.crop((x - radius, y - radius, x + radius, y + radius))))
            embeddings.append(model(torch.stack(patches)).numpy())
    return np.concatenate(embeddings)


def build_views(dataset, selection="molecular", dimensions=32, neighbors=6, seed=0, normalization="auto", patch_radius=32,
                max_features=2000, graph_type="knn", graph_radius=None):
    """Strategies gracefully omit unavailable images; explicit names are strict."""
    strategies = {"molecular", "raw", "propagated", "all"}
    explicit = selection not in strategies
    requested = [s.strip() for s in selection.split(",")] if explicit else []
    visual = dataset.image is not None and (selection in {"raw", "propagated", "all"} or bool(set(requested) & {"X2", "H2"}))
    graph = spatial_graph(dataset.coords, neighbors, graph_type=graph_type, radius=graph_radius)
    views = {"X1": molecular_view(dataset.expression, dimensions, max_features=max_features, seed=seed, normalization=normalization)}
    normalization_text = {"auto": "library normalization and log1p for nonnegative input; skipped for signed input",
                          "counts": "library-size normalization to 10,000 and log1p",
                          "none": "input used without count normalization/log1p"}[normalization]
    descriptions = {"X1": f"RNA: {normalization_text}; variable features, scaled PCA/SVD"}
    for key, value in dataset.extras.items():
        name = f"X_{key}"
        if key == "adt":
            views[name] = adt_view(value, dimensions, seed=seed)
            descriptions[name] = "ADT: log1p centered CLR normalization, variable features, scaled PCA/SVD"
        elif key == "atac":
            views[name] = molecular_view(value, dimensions, max_features=max_features, seed=seed, normalization="none")
            descriptions[name] = "ATAC: released normalized peaks used without count re-normalization, variable features, scaled PCA/SVD"
        else:
            views[name] = molecular_view(value, dimensions, max_features=max_features, seed=seed, normalization=normalization)
            descriptions[name] = f"Separate {key.upper()} molecular view: {normalization_text}; variable features, scaled PCA/SVD"
    if visual:
        image_coords = dataset.image_coords if dataset.image_coords is not None else dataset.coords
        image_scale = 1.0 if dataset.image_coords is not None else dataset.image_scale
        features = image_view(dataset.image, image_coords, image_scale, patch_radius)
        views["X2"] = molecular_view(features, dimensions, seed=seed, normalization="none")
        descriptions["X2"] = "ImageNet-pretrained ResNet18 spot patches, reduced with PCA; not a tissue-specific model"
    for key in list(views):
        h = "H" + key[1:]
        views[h] = graph @ views[key]
        descriptions[h] = f"Symmetric degree-normalized spatial kNN propagation of {key}, with self-loops"
    if explicit:
        missing = set(requested) - views.keys()
        if missing:
            raise ValueError(f"Unavailable views: {', '.join(sorted(missing))}. Available: {', '.join(views)}")
        names = list(dict.fromkeys(requested))
    elif selection == "raw":
        names = [key for key in views if key.startswith("X")]
    elif selection == "propagated":
        names = [key for key in views if key.startswith("H")]
    else:
        names = list(views)
    return {key: views[key] for key in names}, {key: descriptions[key] for key in names}, graph
