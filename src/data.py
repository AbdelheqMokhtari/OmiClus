"""Validated, row-aligned dataset and upload loading."""
from dataclasses import dataclass, field
from pathlib import Path
import json
import numpy as np
from scipy import sparse
from scipy.io import loadmat
from .labels import label_vector, find_mat_labels, align_reference

DATASETS = {
    "hln": "hln", "mouse": "mouse_brain",
    "hln_reference": "hln", "mb_reference": "mouse_brain",
    "hln_spatialglue": "hln_spatialglue", "mouse_brain_spatialglue": "mouse_brain_spatialglue",
    "sim": "simulation", "stereo": "stereo_cite_seq_thymus",
    "spots": "spots_spleen",
}
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_ROOT = ROOT / "data_reference" if (ROOT / "data_reference").exists() else ROOT / "data"


def strings(value):
    return np.array([str(np.asarray(x).reshape(-1)[0]) for x in np.asarray(value).reshape(-1)])


def matrix(value, name):
    x = sparse.csr_matrix(value, dtype=np.float64) if sparse.issparse(value) else np.asarray(value, dtype=np.float64)
    if x.ndim != 2 or min(x.shape) < 1:
        raise ValueError(f"{name} must be a nonempty two-dimensional numeric matrix.")
    if not np.isfinite(x.data if sparse.issparse(x) else x).all():
        raise ValueError(f"{name} contains NaN or infinite values.")
    return x


@dataclass
class Dataset:
    name: str
    expression: object
    coords: np.ndarray
    extras: dict = field(default_factory=dict)
    labels: object = None
    spot_ids: object = None
    image: object = None
    image_scale: float = 1.0
    image_coords: object = None
    reference_info: dict = field(default_factory=dict)
    evaluation_references: dict = field(default_factory=dict)

    def validate(self):
        self.expression = matrix(self.expression, "Gene expression")
        self.coords = matrix(self.coords, "Coordinates")
        n = self.expression.shape[0]
        if n < 3 or self.coords.shape != (n, 2):
            raise ValueError("Provide at least 3 spots, expression rows aligned with an N × 2 (x, y) coordinate matrix.")
        if sparse.issparse(self.coords):
            self.coords = self.coords.toarray()
        for key, value in self.extras.items():
            self.extras[key] = matrix(value, key)
            if self.extras[key].shape[0] != n:
                raise ValueError(f"Extra omics {key} has a different number of spots.")
        if self.labels is not None:
            self.labels = label_vector(self.labels)
            if len(self.labels) != n:
                raise ValueError("Reference labels must have one entry per spot.")
        if self.spot_ids is None:
            self.spot_ids = np.array([str(i) for i in range(n)])
        self.spot_ids = strings(self.spot_ids)
        if len(self.spot_ids) != n or len(set(self.spot_ids)) != n:
            raise ValueError("Spot IDs must be unique and match the expression rows.")
        if not np.isfinite(self.image_scale) or self.image_scale <= 0:
            raise ValueError("Image scale must be finite and positive.")
        return self


def load_dataset(alias, data_dir=None):
    name = DATASETS.get(alias, alias)
    if name not in DATASETS.values():
        raise ValueError(f"Unknown dataset {alias!r}. Choose from {', '.join(DATASETS)}.")
    base = Path(data_dir or DEFAULT_DATA_ROOT)
    folder = base / name
    # Keep compatibility with older temporary fixtures and explicitly named
    # legacy folders while preferring the restored canonical data/ tree.
    legacy = {"hln": "hln_views", "mouse": "mouse_brain_anterior", "sim": "spatialglue_sim",
              "stereo": "stereo_cite_seq", "spots": "spots_spleen"}
    if not folder.exists() and alias in legacy:
        name, folder = legacy[alias], base / legacy[alias]
    if not folder.exists():
        raise OSError(
            f"Dataset folder is missing: {folder}. Restore the untracked data_reference/ benchmark bundle "
            "or pass --data-dir pointing to a directory containing the requested dataset."
        )
    molecular = loadmat(folder / "modality_1_gene_expression/gene_expression.mat")
    spatial = loadmat(folder / "modality_3_spatial_coords/spatial_coords.mat")
    coords = spatial["spatial_coords"]
    ids = molecular.get("spot_ids")
    order = np.arange(len(coords))
    if ids is not None and "spot_ids" in spatial:
        target, source = strings(ids), strings(spatial["spot_ids"])
        if len(set(source)) != len(source) or set(target) != set(source):
            raise ValueError("Expression and coordinate spot IDs do not match uniquely.")
        lookup = {s: i for i, s in enumerate(source)}
        order = np.array([lookup[s] for s in target])
        coords = coords[order]
    labels, reference_info = None, {}
    target_ids = strings(ids) if ids is not None else np.array([str(i) for i in range(len(coords))])
    sources = [(folder / "modality_1_gene_expression/gene_expression.mat", molecular),
               (folder / "modality_3_spatial_coords/spatial_coords.mat", spatial)]
    known = {path for path, _ in sources}
    additional = sorted(set(folder.glob("*.mat")) | set(folder.glob("modality_1_gene_expression/*.mat")) |
                        set(folder.glob("modality_3_spatial_coords/*.mat")))
    sources.extend((path, loadmat(path)) for path in additional if path not in known)
    for path, payload in sources:
        for field_name, values, label_ids in find_mat_labels(payload):
            if label_ids is None and path.name == "spatial_coords.mat" and len(values) == len(order):
                values = values[order]
            aligned = align_reference(values, label_ids, target_ids)
            if labels is not None and not np.array_equal(labels, aligned):
                raise ValueError(f"Conflicting reference annotations in {path.name}:{field_name}. Keep one explicit reference definition per dataset.")
            labels = aligned
            reference_info = {"source_file": str(path.relative_to(folder)), "field": field_name,
                              "kind": "provided_reference", "description": f"Reference labels from {path.name}:{field_name}"}
            if "reference_metadata_json" in payload:
                reference_info.update(json.loads(str(payload["reference_metadata_json"].item())))
            if "reference_spatial_coords" in payload:
                if label_ids is None:
                    raise ValueError("Reference coordinates require spot IDs.")
                ref_ids = strings(label_ids)
                ref_coords = np.asarray(payload["reference_spatial_coords"], dtype=float)
                if ref_coords.shape != (len(ref_ids), 2):
                    raise ValueError("Reference coordinate shape is invalid.")
                lookup = dict(zip(ref_ids, ref_coords))
                common = [i for i, spot in enumerate(target_ids) if spot in lookup]
                if not np.allclose(coords[common], [lookup[target_ids[i]] for i in common], atol=1e-8, rtol=0):
                    raise ValueError("Reference coordinates do not match this sample.")
    extras = {key: molecular[key] for key in ("adt", "atac", "protein") if key in molecular}
    image, scale, image_coords = None, 1.0, None
    # Explicit histology allowlist: never use overview or ground-truth maps as input.
    # The SpatialGlue HLN export has no barcode-matched histology image. The
    # similarly named 10x image kept in data_reference is external and must
    # never silently become an input modality for this benchmark.
    image_filenames = () if name == "hln_spatialglue" else ("hires.png", "tissue_hires_image.png", "lowres.png", "tissue_lowres_image.png")
    for filename in image_filenames:
        candidate = folder / "modality_2_images" / filename
        if candidate.exists():
            image = candidate
            key = "tissue_lowres_scalef" if "lowres" in filename else "tissue_hires_scalef"
            scale = float(np.asarray(spatial.get(key, [[1.0]])).item())
            break
    if image is not None and ("pixel_coords_hires" in spatial or "pixel_coords_fullres" in spatial):
        # Hires images must use the released hires coordinates when present;
        # using full-resolution centers against a hires PNG causes systematic
        # out-of-bounds patches (notably in SPOTS).
        coord_key = "pixel_coords_hires" if "pixel_coords_hires" in spatial else "pixel_coords_fullres"
        pixels = np.asarray(spatial[coord_key], dtype=float)
        # Expression rows are the canonical order; spatial matrices may carry
        # the same IDs in a different order.
        if len(pixels) == len(order):
            pixels = pixels[order]
        from PIL import Image
        width, height = Image.open(image).size
        # Some GEO HLN exports store full-resolution (row, col) coordinates,
        # while the supplied hires PNG is (width, height). Convert them once
        # here so every renderer receives image-pixel coordinates.
        if coord_key == "pixel_coords_fullres" and (pixels[:, 0].max() > height * 1.5 or pixels[:, 1].max() > width * 1.5):
            image_coords = np.column_stack((pixels[:, 1] * width / 11520.0,
                                            pixels[:, 0] * height / 11360.0))
        else:
            image_coords = pixels
        scale = 1.0
    evaluation_references = {}
    evaluation_path = folder / "evaluation_labels.mat"
    if evaluation_path.exists():
        evaluation = loadmat(evaluation_path)
        evaluation_ids = strings(evaluation.get("spot_ids")) if evaluation.get("spot_ids") is not None else target_ids
        for key in ("rna_clusters", "atac_clusters"):
            if key in evaluation:
                evaluation_references[key] = align_reference(evaluation[key], evaluation_ids, target_ids)
    positions = folder / "modality_2_images/tissue_positions_list.csv"
    if positions.exists() and image is not None:
        import csv
        by_id = {}
        with positions.open(newline="") as handle:
            for row in csv.reader(handle):
                if len(row) >= 6:
                    try:
                        by_id[str(row[0])] = (float(row[4]), float(row[5]))
                    except ValueError:
                        continue
        if all(str(spot) in by_id for spot in target_ids):
            factor = 1.0
            factors_path = folder / "scalefactors_json.json"
            if factors_path.exists():
                factor = float(json.loads(factors_path.read_text()).get("tissue_hires_scalef", 1.0))
            image_coords = np.asarray([by_id[str(spot)] for spot in target_ids], dtype=float) * factor
            scale = 1.0
    # SpatialGlue's released HLN export has array-grid coordinates but the
    # matching microscope image has no barcode position table. Preserve the
    # grid for graphs and derive a stable image-space placement for display.
    if image is not None and image_coords is None and name == "hln_spatialglue":
        from PIL import Image
        width, height = Image.open(image).size
        lo, hi = np.min(coords, axis=0), np.max(coords, axis=0)
        image_coords = np.column_stack((np.interp(coords[:, 0], [lo[0], hi[0]], [0.11 * width, 0.91 * width]),
                                        np.interp(coords[:, 1], [lo[1], hi[1]], [0.04 * height, 0.98 * height])))
    return Dataset(name, molecular["gene_expression"], coords, extras, labels, ids, image, scale, image_coords, reference_info, evaluation_references).validate()


def load_matrix(source, kind="expression", key=None):
    """Read numeric NPY, CSV (optional header), or a named MAT matrix. No pickle."""
    name = str(getattr(source, "name", source))
    suffix = Path(name).suffix.lower()
    if hasattr(source, "seek"):
        source.seek(0)
    if suffix == ".npy":
        value = np.load(source, allow_pickle=False)
    elif suffix == ".csv":
        import pandas as pd
        frame = pd.read_csv(source, header=None)
        first = pd.to_numeric(frame.iloc[0], errors="coerce")
        if first.isna().all():
            frame = frame.iloc[1:]
        try:
            value = frame.to_numpy(dtype=float)
        except ValueError as exc:
            raise ValueError("CSV must contain numeric values only, with an optional column header; omit row IDs.") from exc
    elif suffix == ".mat":
        payload = loadmat(source)
        preferred = key or ("spatial_coords" if kind == "coords" else "gene_expression")
        if preferred in payload:
            value = payload[preferred]
        elif key:
            raise ValueError(f"MAT file has no {key!r} matrix.")
        else:
            candidates = [v for k, v in payload.items() if not k.startswith("__") and getattr(v, "ndim", 0) == 2 and getattr(v, "dtype", np.dtype('O')).kind in 'fiu' and min(v.shape) > 1]
            if len(candidates) != 1:
                raise ValueError(f"MAT file is ambiguous. Use key {preferred!r} or specify a matrix key.")
            value = candidates[0]
    else:
        raise ValueError("Supported formats: .mat, .csv, .npy.")
    return matrix(value, kind)
