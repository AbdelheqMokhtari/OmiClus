"""Download verified published references and repair the Stereo-CITE-seq export.

Run from the project root: python scripts/prepare_reference_annotations.py --download
Original standardized Stereo files are preserved under outputs_local/dataset_backups.
No inferred labels or method predictions are manufactured for missing spots.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
from urllib.request import urlretrieve

import h5py
import numpy as np
import pandas as pd
from scipy import sparse
from scipy.io import savemat, loadmat, whosmat

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.data import load_dataset, strings
from src.labels import align_reference, reference_mask

SOURCES = {
    "hln_manual_GC_annot.csv": (
        "https://raw.githubusercontent.com/vitkl/cell2location_paper/master/notebooks/selected_results/lymph_nodes_analysis/manual_GC_annot.csv",
        "d98ca36ad91e0011d3e3c2ee30fa8a36264ad22e001e30712a2021b0b51308b0"),
    "mouse_anterior1_meta.csv": ("1tdP7NcNpiFwkwVbm5EIMEKcqAPjaWU3v", "34377867b0819ad784fbec76f907c7c12d9e9a1ae857a1f4369c1755d3c9250f"),
    "mouse_anterior1_coord.csv": ("1aBZoAt7OJcgNfGiDK9BYMkiNzHEbDKUK", "48c97bdb9b10b161adfe8ad73b90a6a3ac58cc8b70f4f7336bebfe923cee386b"),
    "adata_all_mouse_spleen_rep1.h5ad": ("1K2ByebchGQpg1hM9p57aRKk_5ETg3PdA", "6b3686762355550af42434f3f167251a0f30eb6e2ae017c16b6b48b6816ca6e1"),
    "adata_all_mouse_thymus1.h5ad": ("1uMG1DiAzWl2zHzxZadxcsewWTOvB8YZ9", "50fe1ea065624c59221061851d7d100630d30ba268c4fa6d3a1f459dae91d942"),
}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def save_mat(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp.mat")
    savemat(temporary, payload, do_compression=True)
    temporary.replace(path)


def read_h5_matrix(node):
    if isinstance(node, h5py.Dataset):
        return node[:]
    cls = sparse.csc_matrix if node.attrs["encoding-type"] == "csc_matrix" else sparse.csr_matrix
    return cls((node["data"][:], node["indices"][:], node["indptr"][:]), shape=node.attrs["shape"]).tocsr()


def read_published_reference(path):
    with h5py.File(path) as f:
        ids = f["obs/_index"].asstr()[:]
        node = f["obs/label_origi"]
        categories, codes = node["categories"][:], node["codes"][:]
        labels = np.array([str(categories[c]) if c >= 0 else "" for c in codes])
        return ids, labels, f["obsm/spatial"][:]


def repair_stereo(data_root, raw_root, backup_root):
    folder = data_root / "stereo_cite_seq"
    source = raw_root / "Dataset3_Mouse_Thymus1"
    with h5py.File(source / "adata_RNA.h5ad") as rna, h5py.File(source / "adata_ADT.h5ad") as adt:
        ids, adt_ids = rna["obs/_index"].asstr()[:], adt["obs/_index"].asstr()[:]
        if len(set(ids)) != len(ids) or set(ids) != set(adt_ids):
            raise ValueError("Stereo RNA and ADT spot IDs do not align uniquely.")
        lookup = {s: i for i, s in enumerate(adt_ids)}
        expression, protein = read_h5_matrix(rna["X"]), read_h5_matrix(adt["X"])
        protein = protein[[lookup[s] for s in ids]]
        coords = rna["obsm/spatial"][:]
        payload = {"gene_expression": expression, "adt": protein,
                   "spot_ids": ids.astype(object), "gene_names": rna["var/_index"].asstr()[:].astype(object),
                   "adt_names": adt["var/_index"].asstr()[:].astype(object)}
    for subfolder, content in [("modality_1_gene_expression", payload),
                               ("modality_3_spatial_coords", {"spatial_coords": coords, "spot_ids": ids.astype(object)})]:
        filename = "gene_expression.mat" if subfolder.endswith("expression") else "spatial_coords.mat"
        destination = folder / subfolder / filename
        backup = backup_root / "stereo_cite_seq_mislabeled_simulation" / subfolder / filename
        if destination.exists() and not backup.exists():
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(destination, backup)
        save_mat(destination, content)
    provenance = {
        "sample": "SpatialGlue Dataset3_Mouse_Thymus1 (Stereo-CITE-seq)",
        "source_url": "https://zenodo.org/records/10362607",
        "rna_source": str(source / "adata_RNA.h5ad"), "rna_sha256": sha256(source / "adata_RNA.h5ad"),
        "adt_source": str(source / "adata_ADT.h5ad"), "adt_sha256": sha256(source / "adata_ADT.h5ad"),
        "correction": "Replaced an incorrectly named Simulation3 ADT export with real thymus RNA and ADT; originals backed up.",
        "n_spots": len(ids), "n_genes": expression.shape[1], "n_proteins": protein.shape[1],
    }
    (folder / "dataset_provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")


def save_reference(data_root, alias, ids, labels, metadata):
    dataset = load_dataset(alias, data_root)
    aligned = align_reference(labels, ids, dataset.spot_ids)
    metadata.update(n_annotated=int(reference_mask(aligned).sum()), n_total=len(aligned),
                    n_reference_classes=len(np.unique(aligned[reference_mask(aligned)])),
                    acquired_date="2026-12-07", dataset=dataset.name,
                    missing_policy="Unmatched spots remain unannotated and are excluded only from external metrics.")
    path = data_root / dataset.name / "reference_labels.mat"
    save_mat(path, {"reference_labels": aligned.astype(object), "spot_ids": dataset.spot_ids.astype(object),
                    "reference_spatial_coords": dataset.coords,
                    "reference_metadata_json": json.dumps(metadata)})
    (path.parent / "reference_labels.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(f"{dataset.name}: {metadata['n_annotated']}/{metadata['n_total']} annotated; {metadata['n_reference_classes']} classes", flush=True)
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Download any missing published source files")
    args = parser.parse_args()
    data_root = ROOT / "data"
    folder = data_root / "reference_annotations/sources"
    folder.mkdir(parents=True, exist_ok=True)
    audit = ROOT / "outputs_local/annotation_audit"
    audit.mkdir(parents=True, exist_ok=True)
    inventory = {str(p.relative_to(data_root)): whosmat(p) for p in data_root.glob("*/modality*/*.mat")}
    inventory_file = audit / "original_mat_inventory.json"
    if not inventory_file.exists():
        inventory_file.write_text(json.dumps(inventory, indent=2) + "\n")
    for name, (source, checksum) in SOURCES.items():
        path = folder / name
        if not path.exists():
            if not args.download:
                raise FileNotFoundError(f"Missing {path}. Run with --download.")
            if source.startswith("https://"):
                urlretrieve(source, path)
            else:
                import gdown
                gdown.download(id=source, output=str(path), quiet=False)
        if sha256(path) != checksum:
            raise ValueError(f"Source checksum changed for {name}; inspect it before importing annotations.")

    def source_info(name):
        source, checksum = SOURCES[name]
        return {"source_url": source if source.startswith("https://") else f"https://drive.google.com/file/d/{source}/view",
                "source_sha256": checksum, "downloaded_file": str((folder / name).relative_to(data_root))}

    # These are precisely the binary manual labels used by the source notebook:
    # manual_GC_annot['GC'][manual_GC_annot['GC'].isna()] = 'other'.
    frame = pd.read_csv(folder / "hln_manual_GC_annot.csv", index_col=0)
    hln = load_dataset("hln", data_root)
    if set(frame.index) != set(hln.spot_ids):
        raise ValueError("HLN manual annotations do not exactly match the supplied sample.")
    reports = {}
    reports["hln"] = save_reference(data_root, "hln", frame.index, frame["GC"].fillna("other"), {
        **source_info("hln_manual_GC_annot.csv"), "kind": "manual_histology_binary",
        "description": "cell2location manual germinal-center (GC) versus other tissue annotation; a binary anatomical reference, not a full cell-type map.",
        "publication": "https://doi.org/10.1038/s41587-021-01139-4",
        "source_field": "GC", "alignment": "Exact barcode set: 4035 of 4035 spots.",
        "conversion": "Blank GC entries mean 'other' in the authors' benchmark notebook; this rule is specific to this source.",
        "conversion_source": "https://github.com/vitkl/cell2location_paper/blob/master/notebooks/lymph_nodes_analysis/other_methods/benchmark_analysis_4_RP_curves_with_gold_standard_per_method_GC_non_GC_abundance_pyro.ipynb"})

    meta = pd.read_csv(folder / "mouse_anterior1_meta.csv", index_col=0)
    coords = pd.read_csv(folder / "mouse_anterior1_coord.csv", index_col=0)
    normalize = lambda values: [s.removeprefix("anterior1-").removesuffix(".1") + "-1" for s in values]
    meta.index, coords.index = normalize(meta.index), normalize(coords.index)
    mouse = load_dataset("mouse", data_root)
    common = [s for s in mouse.spot_ids if s in meta.index]
    lookup = {s: i for i, s in enumerate(mouse.spot_ids)}
    error = np.max(np.abs(coords.loc[common].to_numpy()[:, ::-1] - mouse.coords[[lookup[s] for s in common]]))
    if error > 1:
        raise ValueError("SPIRAL anterior1 coordinates do not match the local sample within one full-resolution pixel.")
    reports["mouse"] = save_reference(data_root, "mouse", meta.index, meta["celltype"], {
        **source_info("mouse_anterior1_meta.csv"), "kind": "published_curated_domains",
        "description": "SPIRAL anterior1 marker/H&E-informed reference annotations (12 classes); not the different spatial ATAC-RNA mouse-brain sample.",
        "publication": "https://pmc.ncbi.nlm.nih.gov/articles/PMC10590036/",
        "source_repository": "https://github.com/guott15/SPIRAL",
        "source_field": "celltype", "alignment": "Removed anterior1- prefix and converted .1 barcode suffix to -1; validated swapped source coordinate axes.",
        "max_coordinate_difference_fullres_pixels": float(error), "coordinate_source": source_info("mouse_anterior1_coord.csv")})

    raw_root = data_root / "stereo_cite_seq/_raw/extracted/Data_SpatialGlue/Data_SpatialGlue"
    spleen = load_dataset("spots", data_root)
    with h5py.File(raw_root / "Dataset1_Mouse_Spleen1/adata_RNA.h5ad") as f:
        ids = f["obs/_index"].asstr()[:]
        raw_coords = f["obsm/spatial"][:]
        lookup = {s: i for i, s in enumerate(spleen.spot_ids)}
        order = [lookup[s] for s in ids]
        if (spleen.expression[order] - read_h5_matrix(f["X"])).nnz:
            raise ValueError("Spleen source RNA does not exactly match the local sample.")
    ref_ids, ref_labels, ref_coords = read_published_reference(folder / "adata_all_mouse_spleen_rep1.h5ad")
    order = {s: i for i, s in enumerate(ids)}
    expected = raw_coords[[order[s] for s in ref_ids]][:, ::-1] * [1, -1]
    np.testing.assert_array_equal(expected, ref_coords)
    reports["spots"] = save_reference(data_root, "spots", ref_ids, ref_labels, {
        **source_info("adata_all_mouse_spleen_rep1.h5ad"), "kind": "published_clustering_reference",
        "description": "SpatialGlue spleen replicate 1 label_origi (5 classes), identical to the released RNA_label_origi; published clustering reference, not independent manual cell-type ground truth.",
        "source_notebook": "https://github.com/JinmiaoChenLab/SpatialGlue_notebook/blob/main/Benchmarking_Mouse_Spleen_Fig3f_Fig25d.ipynb",
        "source_field": "obs/label_origi", "alignment": "Exact RNA count equality on 2568 source spots; verified source coordinate-axis transform; 85 local spots have no annotation."})

    repair_stereo(data_root, raw_root, ROOT / "outputs_local/dataset_backups")
    stereo = load_dataset("stereo", data_root)
    ref_ids, ref_labels, ref_coords = read_published_reference(folder / "adata_all_mouse_thymus1.h5ad")
    lookup = {s: i for i, s in enumerate(stereo.spot_ids)}
    expected = stereo.coords[[lookup[s] for s in ref_ids]] * [1, -1]
    np.testing.assert_array_equal(expected, ref_coords)
    reports["stereo"] = save_reference(data_root, "stereo", ref_ids, ref_labels, {
        **source_info("adata_all_mouse_thymus1.h5ad"), "kind": "published_clustering_reference",
        "description": "Real Stereo-CITE-seq mouse thymus replicate 1, SpatialGlue label_origi (8 classes), identical to RNA_label_origi; published clustering reference, not independent manual cell-type ground truth.",
        "source_notebook": "https://github.com/JinmiaoChenLab/SpatialGlue_notebook/blob/main/Benchmarking_Mouse_Thymus_Fig3a_Fig17a_Fig18a_Fig19a.ipynb",
        "source_field": "obs/label_origi", "alignment": "Exact spot IDs and y-axis-flipped source coordinates; 229 spots lack reference labels."})
    reports["sim"] = {"kind": "synthetic_ground_truth", "source": "Existing true_labels fields in both standardized MAT files; unchanged."}
    (audit / "annotation_sources.json").write_text(json.dumps(reports, indent=2) + "\n")


if __name__ == "__main__":
    main()
