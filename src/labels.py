"""Reference annotation discovery, missing-label handling and provenance.

Predicted clustering columns (e.g. cluster_labels, mclust, SpatialGlue) are
intentionally not discovered as references.
"""
import re
import numpy as np

LABEL_KEYS = {"truelabels", "truelabel", "groundtruth", "groundtruthlabels",
              "referencelabels", "labelorigi", "labels", "label",
              "annotation", "annotations", "celltype", "celltypes", "classlabels"}
MISSING = {"", "nan", "none", "null", "na", "n/a", "unknown", "unlabeled", "unlabelled", "-1", "-1.0"}


def label_vector(value):
    """Normalize MATLAB cells/numeric vectors without turning missing into a class."""
    result = []
    for cell in np.asarray(value, dtype=object).reshape(-1):
        while isinstance(cell, np.ndarray):
            if cell.size == 0:
                cell = None
                break
            if cell.size != 1:
                raise ValueError("Each reference label must be a scalar, not a feature vector.")
            cell = cell.item()
        if isinstance(cell, bytes):
            cell = cell.decode("utf-8")
        text = str(cell).strip()
        if text.lower() in MISSING:
            text = ""
        elif isinstance(cell, (float, np.floating)) and np.isfinite(cell) and cell.is_integer():
            text = str(int(cell))
        result.append(text)
    return np.asarray(result, dtype=str)


def reference_mask(value):
    return label_vector(value) != ""


def _key(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def find_mat_labels(payload):
    """Return (field path, labels, optional IDs) from top-level or nested structs."""
    found = []

    def visit(value, path="", inherited_ids=None):
        if isinstance(value, np.ndarray) and value.dtype.names:
            if value.size != 1:
                return
            record = value.reshape(-1)[0]
            value = {name: record[name] for name in value.dtype.names}
        if isinstance(value, np.ndarray) and value.dtype == object and value.size == 1:
            item = value.item()
            if isinstance(item, (dict, np.ndarray)):
                return visit(item, path, inherited_ids)
        if not isinstance(value, dict):
            return
        ids = next((v for k, v in value.items() if _key(k) in {"spotids", "barcodes", "cellids"}), inherited_ids)
        for key, child in value.items():
            if key.startswith("__"):
                continue
            child_path = f"{path}.{key}" if path else key
            if _key(key) in LABEL_KEYS:
                shape = np.asarray(child).shape
                if len(shape) > 2 or (len(shape) == 2 and min(shape) > 1):
                    raise ValueError(f"Reference field {child_path} must be a label vector.")
                found.append((child_path, label_vector(child), ids))
            else:
                visit(child, child_path, ids)

    visit(payload)
    return found


def align_reference(labels, source_ids, target_ids):
    labels = label_vector(labels)
    target_ids = np.asarray(target_ids).astype(str)
    if source_ids is None:
        if len(labels) != len(target_ids):
            raise ValueError("Reference labels without spot IDs must have one entry per expression row.")
        return labels
    # Barcode arrays are strings, not labels: do not interpret IDs such as -1 as missing.
    source_ids = np.array([str(np.asarray(x).reshape(-1)[0]) for x in np.asarray(source_ids).reshape(-1)])
    if len(source_ids) != len(labels) or len(set(source_ids)) != len(source_ids):
        raise ValueError("Reference spot IDs must be unique and match the label count.")
    if not set(source_ids) & set(target_ids):
        raise ValueError("Reference annotations have no spot IDs in common with this dataset.")
    lookup = dict(zip(source_ids, labels))
    return np.array([lookup.get(spot, "") for spot in target_ids])


def reference_summary(dataset):
    if dataset.labels is None:
        count, classes = 0, 0
    else:
        mask = reference_mask(dataset.labels)
        count = int(mask.sum())
        classes = len(np.unique(dataset.labels[mask]))
    return {**dataset.reference_info, "n_annotated": count,
            "n_total": len(dataset.coords), "coverage": count / len(dataset.coords),
            "n_reference_classes": classes,
            "external_metrics_available": count >= 2 and classes >= 2}
