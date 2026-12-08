"""Spatial overlays and seeded t-SNE display projections."""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
from sklearn.manifold import TSNE
from threadpoolctl import threadpool_limits


def distribution_plot(labels):
    """Simple cluster-size distribution used in the paper-style summary."""
    labels, counts = np.unique(np.asarray(labels), return_counts=True)
    fig, ax = plt.subplots(figsize=(6, 4), constrained_layout=True)
    bars = ax.bar([str(int(label) + 1) for label in labels], counts, color="#4472c4")
    ax.bar_label(bars, padding=3, fontsize=9)
    ax.set(title="Cluster distribution", xlabel="Cluster", ylabel="Spots")
    ax.grid(axis="y", alpha=0.2)
    return fig


def spatial_plot(dataset, labels):
    fig, ax = plt.subplots(figsize=(7, 6), constrained_layout=True)
    coords = (np.asarray(dataset.image_coords).copy() if dataset.image_coords is not None else dataset.coords.copy())
    if dataset.image is not None:
        if hasattr(dataset.image, "seek"):
            dataset.image.seek(0)
        tissue = Image.open(dataset.image).convert("RGB")
        ax.imshow(tissue)
        if dataset.image_coords is None:
            coords *= dataset.image_scale
    cmap = plt.get_cmap("tab20", int(max(labels)) + 1)
    points = ax.scatter(coords[:, 0], coords[:, 1], c=labels, cmap=cmap, s=10, alpha=0.8,
                        vmin=-0.5, vmax=max(labels) + 0.5)
    if dataset.image is None:
        ax.invert_yaxis()
    ax.set_aspect("equal")
    ax.set_title("Spatial domains")
    ax.set_xlabel("x (image pixels)" if dataset.image is not None else "x")
    ax.set_ylabel("y (image pixels)" if dataset.image is not None else "y")
    fig.colorbar(points, ax=ax, label="Cluster", ticks=np.unique(labels), shrink=0.7)
    return fig


@threadpool_limits.wrap(limits=2)
def embedding_plot(embedding, labels, seed=0):
    z = np.asarray(embedding)
    init = "pca" if min(z.shape) >= 2 else "random"
    xy = TSNE(n_components=2, perplexity=min(30.0, max(1.0, (len(z) - 1) / 3)),
              init=init, learning_rate="auto", random_state=seed).fit_transform(z)
    fig, ax = plt.subplots(figsize=(7, 6), constrained_layout=True)
    ax.scatter(xy[:, 0], xy[:, 1], c=labels, cmap=plt.get_cmap("tab20", int(max(labels)) + 1), s=10, alpha=0.8,
               vmin=-0.5, vmax=max(labels) + 0.5)
    ax.set(title="t-SNE of the learned embedding", xlabel="t-SNE 1", ylabel="t-SNE 2")
    return fig
