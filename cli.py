"""Command line entry point for spatial LMGEC."""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from src.data import DATASETS, ROOT, load_dataset
from src.pipeline import run, write_mat
from src.plotting import spatial_plot, embedding_plot, distribution_plot

DEFAULT_K = {
    "hln": 10, "hln_views": 6,
    "mouse": 14, "mouse_brain_anterior": 14,
    "sim": 5, "spatialglue_sim": 5,
    "stereo": 8, "stereo_cite_seq": 8,
    "spots": 5, "spots_spleen_rep1": 5,
    "hln_spatialglue": 10, "mouse_brain_spatialglue": 15,
}
REFERENCE_DATA_ROOT = ROOT / "data_reference" if (ROOT / "data_reference").exists() else ROOT / "data"

CLI_DATASET_ALIASES = {
    # The paper-comparison names use the released SpatialGlue inputs. The old
    # aliases remain available through hln_views/mouse_brain_anterior.
    "hln": "hln", "hln_reference": "hln",
    "mouse": "mouse_brain", "mb_reference": "mouse_brain",
}


def _number(value):
    return None if value is None else round(float(value), 4)


def _short_report(result, dataset):
    metrics = {key: _number(value) for key, value in result.report["metrics"].items()}
    features = {name: int(value.shape[1]) for name, value in result.views.items()}
    raw_features = {"RNA": int(dataset.expression.shape[1])}
    raw_features.update({name.upper(): int(value.shape[1]) for name, value in dataset.extras.items()})
    if dataset.image is not None:
        raw_features["IMAGE_PATCH_EMBEDDING"] = 512
    return {
        "dataset": dataset.name, "spots": int(len(dataset.coords)),
        "clusters": int(result.report["k"]), "raw_features": raw_features, "features": features,
        "embedding_features": int(result.result.embedding.shape[1]),
        "views": list(result.views), "metrics": metrics,
        "cluster_sizes": {str(int(label) + 1): int(count) for label, count in zip(*__import__("numpy").unique(result.result.labels, return_counts=True))},
        "image_enabled": bool(dataset.image is not None and any(name in result.views for name in ("X2", "H2"))),
        "comparison_reference": "Liu et al., AAAI 2026 CRCT (DOI: 10.1609/aaai.v40i9.37646)",
    }


def _attach_image(dataset, alias, image_arg, data_dir):
    """Opt-in histology image, with benchmark grid-to-pixel scaling when needed."""
    root = Path(data_dir)
    if image_arg not in (None, "auto"):
        image = Path(image_arg)
        if not image.is_absolute():
            image = Path.cwd() / image
        if not image.exists():
            raise ValueError(f"Image file does not exist: {image}")
        dataset.image = image
        return
    # CLI aliases may be renamed to their canonical output name (for example
    # ``hln`` is reported as ``hln`` while its source folder is
    # ``hln_spatialglue``). Resolve the source folder from the alias first.
    source_name = {"hln": "hln", "mouse": "mouse_brain"}.get(alias, dataset.name)
    folder = root / source_name
    for candidate in (folder / "modality_2_images/hires.png", folder / "modality_2_images/tissue_hires_image.png",
                      folder / "modality_2_images/lowres.png", folder / "modality_2_images/tissue_lowres_image.png"):
        if candidate.exists():
            dataset.image = candidate
            scale_file = folder / "scalefactors_json.json"
            if scale_file.exists() and dataset.image_coords is None:
                factors = json.loads(scale_file.read_text())
                key = "tissue_lowres_scalef" if "lowres" in candidate.name else "tissue_hires_scalef"
                dataset.image_scale = float(factors["spot_diameter_fullres"]) * float(factors[key])
            return
    # The released SpatialGlue h5ad contains grid coordinates but no image.
    # These are the matching 10x full-resolution images supplied with the repo.
    big_images = {"hln": ROOT / "data/V1_Human_Lymph_Node/image.tif",
                  "mouse": ROOT / "data/V1_Mouse_Brain_Sagittal_Anterior/image.tif"}
    image = big_images.get(alias)
    if image is None or not image.exists():
        raise ValueError(f"No automatic histology image is configured for {alias}; pass --image PATH.")
    dataset.image = image
    # Visium grid coordinates in the benchmark are array indices. The matching
    # full-resolution scale factor is stored beside the supplied 10x image.
    scale_file = image.parent / "spatial/scalefactors_json.json"
    if scale_file.exists():
        dataset.image_scale = float(json.loads(scale_file.read_text())["spot_diameter_fullres"])


def _save_cli_result(result, dataset, base_dir, timestamp, plots=True):
    folder = Path(base_dir) / dataset.name / timestamp
    folder.mkdir(parents=True, exist_ok=True)
    report = _short_report(result, dataset)
    (folder / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    write_mat(folder / "views_embeddings.mat", result, dataset)
    import numpy as np
    np.savetxt(folder / "clusters.csv", np.column_stack((dataset.spot_ids, result.result.labels)),
               fmt="%s", delimiter=",", header="spot_id,cluster", comments="")
    if plots:
        import matplotlib.pyplot as plt
        for name, figure in [("spatial.png", spatial_plot(dataset, result.result.labels)),
                             ("tsne.png", embedding_plot(result.result.embedding, result.result.labels, result.report["seed"])),
                             ("distribution.png", distribution_plot(result.result.labels))]:
            figure.savefig(folder / name, dpi=160)
            plt.close(figure)
    return folder, report


def parser():
    p = argparse.ArgumentParser(description="Spatial multi-omics clustering with PyTorch LMGEC")
    p.add_argument("--dataset", default="hln", help="hln, mouse, sim, stereo, spots, folder name, or all")
    p.add_argument("--data-dir", type=Path, default=REFERENCE_DATA_ROOT)
    p.add_argument("--k", "--K", "-K", type=int, help="Number of clusters (HLN defaults to 10; override explicitly when needed)")
    p.add_argument("--views", default="all", help="View strategy: molecular, raw, propagated, all, or comma-separated view names")
    p.add_argument("--dimensions", type=int, default=32, help="Features retained per molecular/image view (default: 32)")
    p.add_argument("--neighbors", type=int, default=6, help="Spatial graph k-neighbors (default: 6)")
    p.add_argument("--temperature", type=float, default=10.0, help="LMGEC view-weight temperature (default: 10)")
    p.add_argument("--max-iter", type=int, default=30, help="Maximum alternating optimization iterations (default: 30)")
    p.add_argument("--tolerance", type=float, default=1e-6, help="Stop when objective change is below this value (default: 1e-6)")
    p.add_argument("--seed", type=int, default=0, help="Random seed for projections, optimization, and display (default: 0)")
    p.add_argument("--normalization", choices=["auto", "counts", "none"], default="auto", help="RNA normalization mode (default: auto)")
    p.add_argument("--patch-radius", type=int, default=32, help="Histology patch radius in image pixels (default: 32)")
    p.add_argument("--max-features", type=int, default=2000, help="Maximum informative genes/peaks retained per molecular view (default: 2000)")
    p.add_argument("--graph", dest="graph_type", choices=["knn", "mutual_knn", "radius", "gaussian", "delaunay", "gabriel"], default="knn", help="Spatial graph construction method (default: knn)")
    p.add_argument("--graph-radius", type=float, help="Radius for --graph radius (auto-derived when omitted)")
    p.add_argument("--image", nargs="?", const="auto", help="Enable histology patch features; optionally provide an image path (default: matching full-resolution image)")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--precomputed-views", type=Path)
    group.add_argument("--precomputed-embedding", type=Path)
    p.add_argument("--output-dir", type=Path, default=ROOT / "results", help="Base output folder (default: results/)")
    p.add_argument("--no-save", action="store_true", help="Do not create the timestamped result folder")
    p.add_argument("--no-plots", action="store_true", help="Skip visualization PNGs")
    return p


def main(argv=None):
    p = parser()
    args = p.parse_args(argv)
    if args.dataset == "all" and (args.precomputed_views or args.precomputed_embedding):
        p.error("Precomputed artifacts can only be used with one dataset at a time.")
    aliases = ["hln", "mouse", "sim", "stereo", "spots"] if args.dataset == "all" else [args.dataset]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    try:
        for alias in aliases:
            dataset = load_dataset(CLI_DATASET_ALIASES.get(alias, alias), args.data_dir)
            # Histology is opt-in on the CLI; keeping the reference image in
            # data_reference must not silently add image features to a run.
            if args.image is None:
                dataset.image = None
                dataset.image_coords = None
            # Keep the public CLI result namespace canonical even though the
            # exact source export is stored separately for provenance.
            if alias == "hln":
                dataset.name = "hln"
            if args.image is not None:
                _attach_image(dataset, alias, args.image, args.data_dir)
            k = args.k if args.k is not None else DEFAULT_K.get(alias, DEFAULT_K.get(dataset.name, 5))
            result = run(dataset, k=k, selection=args.views, dimensions=args.dimensions,
                         neighbors=args.neighbors, temperature=args.temperature, max_iter=args.max_iter,
                         tolerance=args.tolerance, seed=args.seed, normalization=args.normalization,
                         patch_radius=args.patch_radius, max_features=args.max_features, graph_type=args.graph_type,
                         graph_radius=args.graph_radius, precomputed_views=args.precomputed_views,
                         precomputed_embedding=args.precomputed_embedding)
            summary = _short_report(result, dataset)
            print(f"\n{dataset.name}  spots={summary['spots']}  clusters={summary['clusters']}")
            print("raw features:", ", ".join(f"{name}={count}" for name, count in summary["raw_features"].items()))
            print("views:", ", ".join(summary["views"]))
            print("reduced features:", ", ".join(f"{name}={count}" for name, count in summary["features"].items()))
            print("metrics:", "  ".join(f"{name}={value:.4f}" for name, value in summary["metrics"].items() if value is not None))
            if not args.no_save:
                folder, _ = _save_cli_result(result, dataset, args.output_dir, timestamp, plots=not args.no_plots)
                try:
                    display_folder = folder.relative_to(ROOT)
                except ValueError:
                    display_folder = folder
                print("saved:", display_folder)
    except (ValueError, KeyError, OSError, RuntimeError) as exc:
        print(f"LMGEC: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
