import json
import numpy as np
import pytest
from scipy.io import savemat, loadmat
from src.data import Dataset, load_dataset
from src.labels import label_vector, reference_mask, find_mat_labels, align_reference, reference_summary
from src.metrics import evaluate
from src.views import spatial_graph
from src.pipeline import run, write_mat


def test_nested_mat_reference_discovery(tmp_path):
    path = tmp_path / "nested.mat"
    savemat(path, {"metadata": {"Ground_Truth": [1, 2, 1], "spot_ids": ["c", "a", "b"]},
                  "cluster_labels": [9, 9, 9]})
    found = find_mat_labels(loadmat(path))
    assert len(found) == 1 and found[0][0] == "metadata.Ground_Truth"
    labels = align_reference(found[0][1], found[0][2], ["a", "b", "c", "d"])
    assert labels.tolist() == ["2", "1", "1", ""]


def test_missing_annotations_are_not_classes():
    values = np.array([None, np.nan, "", "unknown", -1, 0, "B cell", "GC"], dtype=object)
    assert reference_mask(values).tolist() == [False] * 5 + [True] * 3
    assert label_vector([0.0, 1.0]).tolist() == ["0", "1"]


def test_partial_external_evaluation_excludes_unannotated_spots():
    z = np.array([[0, 0], [1, 0], [10, 0], [11, 0], [5, 5]])
    graph = spatial_graph(z, 2)
    reference = np.array(["a", "a", "b", "b", ""])
    metrics = evaluate(z, [0, 0, 1, 1, 0], graph, reference)
    assert metrics["nmi"] == pytest.approx(1)
    assert metrics["ari"] == pytest.approx(1)
    assert metrics["f1_macro_matched"] == pytest.approx(1)
    assert metrics["silhouette"] is not None
    assert evaluate(z, [0, 0, 1, 1, 0], graph, ["a", "", "", "", ""])["nmi"] is None


def test_reference_alignment_rejects_duplicate_or_unrelated_ids():
    with pytest.raises(ValueError, match="unique"):
        align_reference([0, 1], ["a", "a"], ["a", "b"])
    with pytest.raises(ValueError, match="no spot IDs"):
        align_reference([0, 1], ["x", "y"], ["a", "b"])


def _dataset_files(tmp_path):
    folder = tmp_path / "hln_views"
    (folder / "modality_1_gene_expression").mkdir(parents=True)
    (folder / "modality_3_spatial_coords").mkdir()
    ids, coords = ["a", "b", "c"], np.array([[0, 0], [1, 0], [2, 0]])
    savemat(folder / "modality_1_gene_expression/gene_expression.mat", {"gene_expression": np.eye(3), "spot_ids": ids})
    savemat(folder / "modality_3_spatial_coords/spatial_coords.mat", {"spatial_coords": coords, "spot_ids": ids})
    return folder, ids, coords


def test_loader_reads_separate_mat_labels_and_metadata(tmp_path):
    folder, ids, coords = _dataset_files(tmp_path)
    savemat(folder / "reference_labels.mat", {"reference_labels": ["A", "B"], "spot_ids": ["c", "a"],
                "reference_spatial_coords": coords[[2, 0]],
                "reference_metadata_json": json.dumps({"kind": "manual_histology_binary"})})
    data = load_dataset("hln", tmp_path)
    assert data.labels.tolist() == ["B", "", "A"]
    assert reference_summary(data)["n_annotated"] == 2
    assert data.reference_info["kind"] == "manual_histology_binary"


def test_loader_rejects_wrong_sample_coordinates(tmp_path):
    folder, ids, coords = _dataset_files(tmp_path)
    savemat(folder / "reference_labels.mat", {"reference_labels": [1, 2, 1], "spot_ids": ids,
                "reference_spatial_coords": coords + 10})
    with pytest.raises(ValueError, match="coordinates do not match"):
        load_dataset("hln", tmp_path)


def test_conflicting_reference_definitions_raise(tmp_path):
    folder, ids, coords = _dataset_files(tmp_path)
    savemat(folder / "annotations.mat", {"true_labels": [1, 2, 1], "spot_ids": ids})
    savemat(folder / "other.mat", {"true_labels": [1, 1, 2], "spot_ids": ids})
    with pytest.raises(ValueError, match="Conflicting"):
        load_dataset("hln", tmp_path)


def test_mat_export_preserves_partial_reference_labels(tmp_path):
    data = Dataset("test", np.array([[20, 1], [19, 2], [1, 20], [2, 19], [5, 4]]),
                   np.c_[np.arange(5), np.zeros(5)], labels=["A", "A", "B", "B", ""],
                   reference_info={"kind": "published_clustering_reference"}).validate()
    result = run(data, k=2, dimensions=2)
    path = tmp_path / "result.mat"
    write_mat(path, result, data)
    saved = loadmat(path)
    assert reference_mask(saved["reference_labels"]).sum() == 4
    assert result.report["reference_annotation"]["n_annotated"] == 4
    assert result.report["reference_annotation"]["kind"] == "published_clustering_reference"
