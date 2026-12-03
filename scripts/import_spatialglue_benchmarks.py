"""Import the released SpatialGlue HLN and mouse-brain benchmarks.

The archive is kept as the source of truth. This script converts only the
paired modalities and coordinates into the MAT layout consumed by LMGEC; it
does not invent labels for the released samples.
"""
import argparse
import json
from pathlib import Path

import h5py
import numpy as np
from scipy import sparse
from scipy.io import savemat


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "data/stereo_cite_seq/_raw/extracted/Data_SpatialGlue/Data_SpatialGlue"


def read_h5_matrix(node):
    if isinstance(node, h5py.Dataset):
        return node[:]
    encoding = node.attrs.get("encoding-type", b"")
    if isinstance(encoding, bytes):
        encoding = encoding.decode()
    cls = sparse.csc_matrix if encoding == "csc_matrix" else sparse.csr_matrix
    shape = tuple(int(x) for x in node.attrs["shape"])
    return cls((node["data"][:], node["indices"][:], node["indptr"][:]), shape=shape)


def read_h5ad(path):
    with h5py.File(path, "r") as handle:
        ids = handle["obs/_index"].asstr()[:]
        names = handle["var/_index"].asstr()[:]
        matrix = read_h5_matrix(handle["X"])
        coords = np.asarray(handle["obsm/spatial"][:], dtype=float)
    if matrix.shape[0] != len(ids) or coords.shape != (len(ids), 2):
        raise ValueError(f"Invalid aligned source shapes in {path}")
    return ids, names, matrix, coords


def read_cluster_labels(path):
    with h5py.File(path, "r") as handle:
        output = {}
        for key, target in (("RNA_clusters", "rna_clusters"), ("ATAC_clusters", "atac_clusters")):
            if key not in handle.get("obs", {}):
                continue
            node = handle[f"obs/{key}"]
            categories = node["categories"].asstr()[:]
            output[target] = np.asarray([categories[int(code)] for code in node["codes"][:]], dtype=object)
        return output


def import_hln_ground_truth(path):
    """Import the authors' A1 ``label_origi`` annotation sidecar."""
    with h5py.File(path, "r") as handle:
        ids = handle["obs/_index"].asstr()[:]
        node = handle["obs/label_origi"]
        categories = node["categories"][:]
        labels = np.asarray([categories[int(code)] for code in node["codes"][:]], dtype=object)
    save_mat(ROOT / "data/hln_spatialglue/reference_labels.mat", {
        "reference_labels": labels, "spot_ids": ids.astype(object),
        "reference_metadata_json": json.dumps({
            "source": "SpatialGlue authors' benchmark result bundle",
            "source_file": "adata_all_human_lymph_node_A1.h5ad:obs/label_origi",
            "source_url": "https://drive.google.com/drive/folders/1HWdVjYvQ9jDQnjcheAMN6qndXiHRPnWs",
            "kind": "manual_H_and_E_anatomical_domains",
            "description": "Authors' original A1 manual tissue-domain labels used for SpatialGlue benchmark evaluation.",
            "n_annotated": int(len(labels)), "n_total": int(len(labels)),
            "n_reference_classes": int(len(np.unique(labels))),
        }),
    })
    (ROOT / "data/hln_spatialglue/reference_labels.json").write_text(json.dumps({
        "source": "SpatialGlue authors' benchmark result bundle",
        "source_file": "adata_all_human_lymph_node_A1.h5ad:obs/label_origi",
        "source_url": "https://drive.google.com/drive/folders/1HWdVjYvQ9jDQnjcheAMN6qndXiHRPnWs",
        "kind": "manual_H_and_E_anatomical_domains",
        "n_annotated": int(len(labels)), "n_total": int(len(labels)),
        "n_reference_classes": int(len(np.unique(labels))),
    }, indent=2) + "\n")
    print(f"hln_spatialglue labels: {len(labels)} spots, {len(np.unique(labels))} classes")


def save_mat(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp.mat")
    savemat(temporary, payload, do_compression=True)
    temporary.replace(path)


def import_dataset(source_root, name, folder_name, rna_file, extra_file, extra_key, extra_name, min_spatial_features=None):
    source = source_root / name
    rna_ids, gene_names, rna, coords = read_h5ad(source / rna_file)
    extra_ids, extra_names, extra, extra_coords = read_h5ad(source / extra_file)
    if not np.array_equal(rna_ids, extra_ids):
        raise ValueError(f"RNA and {extra_key} spot IDs differ in {name}")
    if not np.array_equal(coords, extra_coords):
        raise ValueError(f"RNA and {extra_key} coordinates differ in {name}")
    filter_note = None
    if min_spatial_features is not None:
        with h5py.File(source / rna_file, "r") as handle:
            feature_counts = np.asarray(handle["obs/nFeature_Spatial"][:], dtype=float)
        keep = feature_counts >= min_spatial_features
        if keep.shape != (len(rna_ids),):
            raise ValueError("nFeature_Spatial is not aligned with the RNA rows")
        rna_ids, rna, coords = rna_ids[keep], rna[keep], coords[keep]
        extra = extra[keep]
        filter_note = f"nFeature_Spatial >= {min_spatial_features}; retained {int(keep.sum())}/{len(keep)} spots"
    folder = ROOT / "data" / folder_name
    save_mat(folder / "modality_1_gene_expression/gene_expression.mat", {
        "gene_expression": rna, extra_key: extra,
        "spot_ids": rna_ids.astype(object), "gene_names": gene_names.astype(object),
        f"{extra_name}_names": extra_names.astype(object),
    })
    save_mat(folder / "modality_3_spatial_coords/spatial_coords.mat", {
        "spatial_coords": coords, "spot_ids": rna_ids.astype(object),
    })
    evaluation = read_cluster_labels(source / rna_file)
    if evaluation:
        if min_spatial_features is not None:
            with h5py.File(source / rna_file, "r") as handle:
                keep = np.asarray(handle["obs/nFeature_Spatial"][:], dtype=float) >= min_spatial_features
            evaluation = {key: value[keep] for key, value in evaluation.items()}
        save_mat(folder / "evaluation_labels.mat", {**evaluation, "spot_ids": rna_ids.astype(object)})
    provenance = {
        "source": "SpatialGlue released benchmark archive",
        "source_url": "https://zenodo.org/records/10362607",
        "source_dataset": name, "rna_file": rna_file, "extra_file": extra_file,
        "modalities": ["RNA", extra_name.upper()], "n_spots": int(rna.shape[0]),
        "n_genes": int(rna.shape[1]), f"n_{extra_name}": int(extra.shape[1]),
        "labels": "not imported; the released benchmark files contain no ground-truth labels",
        "evaluation_references": "RNA_clusters and ATAC_clusters are released modality partitions used only for RNA/ATAC consistency; they are not biological ground truth",
        "coordinate_source": "obsm/spatial from the RNA h5ad; row order checked against every modality",
    }
    if filter_note:
        provenance["filter"] = filter_note
    (folder / "dataset_provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    print(f"{folder_name}: spots={rna.shape[0]}, RNA={rna.shape[1]}, {extra_name}={extra.shape[1]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--hln-ground-truth", type=Path, help="Authors' A1 result h5ad containing obs/label_origi")
    args = parser.parse_args()
    import_dataset(args.source_root, "Dataset11_Human_Lymph_Node_A1", "hln_spatialglue",
                   "adata_RNA.h5ad", "adata_ADT.h5ad", "adt", "adt")
    import_dataset(args.source_root, "Dataset7_Mouse_Brain_ATAC", "mouse_brain_spatialglue",
                   "adata_RNA.h5ad", "adata_peaks_normalized.h5ad", "atac", "atac", min_spatial_features=200)
    if args.hln_ground_truth:
        import_hln_ground_truth(args.hln_ground_truth)


if __name__ == "__main__":
    main()
