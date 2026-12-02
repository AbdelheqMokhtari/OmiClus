from io import BytesIO
import json
import numpy as np
import pytest
import torch
from scipy import sparse
from scipy.io import savemat
from src.data import Dataset, load_dataset, load_matrix
from src.lmgec_torch import lmgec, update_rule_W, update_rule_F, update_rule_G
from src.views import spatial_graph, molecular_view, build_views
from src.metrics import evaluate
from src.pipeline import run, save_run


@pytest.fixture
def small():
    rng = np.random.default_rng(42)
    expression = np.r_[rng.poisson([20, 2, 1, 3], (15, 4)), rng.poisson([1, 3, 20, 2], (15, 4))]
    coords = np.c_[np.arange(30), np.zeros(30)]
    return Dataset("test", sparse.csr_matrix(expression), coords, labels=np.repeat([0, 1], 15)).validate()


def test_torch_updates_match_numpy_reference():
    rng = np.random.default_rng(3)
    x, f = rng.normal(size=(12, 5)), rng.normal(size=(3, 2))
    g = np.repeat(np.arange(3), 4)
    u, _, vh = np.linalg.svd(x.T @ f[g], full_matrices=False)
    expected_w = u @ vh
    w = update_rule_W(torch.tensor(x), torch.tensor(f), torch.tensor(g)).numpy()
    np.testing.assert_allclose(w, expected_w, atol=1e-12)
    np.testing.assert_allclose(w.T @ w, np.eye(2), atol=1e-12)
    z = x @ w
    expected_g = np.square(z[:, None] - f[None]).mean(axis=2).argmin(axis=1)
    np.testing.assert_array_equal(update_rule_G(torch.tensor(z), torch.tensor(f)), expected_g)
    expected_f = np.stack([z[g == c].mean(axis=0) for c in range(3)])
    np.testing.assert_allclose(update_rule_F(torch.tensor(z), torch.tensor(g), 3), expected_f)


def test_graph_is_symmetric_normalized_with_self_loops():
    coords = np.array([[0, 0], [1, 0], [3, 0]])
    g = spatial_graph(coords, 1).toarray()
    a = np.array([[1, 1, 0], [1, 1, 1], [0, 1, 1]])
    expected = a / np.sqrt(a.sum(axis=1)[:, None] * a.sum(axis=1)[None, :])
    np.testing.assert_allclose(g, expected)
    assert np.max(np.abs(np.linalg.eigvalsh(g))) <= 1 + 1e-12


def test_determinism_stable_weights_and_embedding(small):
    views, _, _ = build_views(small, dimensions=3)
    first = lmgec(list(views.values()), 2, temperature=1e-12, seed=7)
    second = lmgec(list(views.values()), 2, temperature=1e-12, seed=7)
    np.testing.assert_array_equal(first.labels, second.labels)
    np.testing.assert_allclose(first.embedding, second.embedding)
    assert np.isfinite(first.embedding).all()
    assert first.weights.sum() == pytest.approx(1)
    assert len(set(first.labels)) == 2
    assert first.logs


def test_metrics_are_permutation_invariant(small):
    labels = 1 - small.labels.astype(int)
    z = np.c_[labels, np.arange(30) / 100]
    scores = evaluate(z, labels, spatial_graph(small.coords), small.labels)
    for metric in ["nmi", "ari", "f1_macro_matched"]:
        assert scores[metric] == pytest.approx(1)
    assert 0 <= scores["spatial_neighbor_coherence"] <= 1


def test_persistence_round_trip_and_wrong_data_rejection(small, tmp_path):
    first = run(small, k=2, dimensions=3)
    save_run(first, small, tmp_path)
    path = tmp_path / "test_views_embeddings.mat"
    again = run(small, k=2, precomputed_views=path)
    np.testing.assert_allclose(first.result.embedding, again.result.embedding)
    reused = run(small, k=2, precomputed_embedding=path)
    assert not reused.result.logs
    assert "KMeans" in reused.report["embedding_nature"]
    assert json.loads((tmp_path / "benchmark_results.json").read_text())["test"]["k"] == 2
    small.coords = small.coords[::-1].copy()
    with pytest.raises(ValueError, match="different data"):
        run(small, k=2, precomputed_views=path)


def test_missing_image_and_invalid_explicit_view(small):
    views, _, _ = build_views(small, "all")
    assert set(views) == {"X1", "H1"}
    with pytest.raises(ValueError, match="Unavailable views"):
        build_views(small, "X1,X2")


def test_dataset_alignment_and_no_ground_truth_image(tmp_path):
    root = tmp_path / "spatialglue_sim"
    for name in ["modality_1_gene_expression", "modality_2_images", "modality_3_spatial_coords"]:
        (root / name).mkdir(parents=True)
    savemat(root / "modality_1_gene_expression/gene_expression.mat", {"gene_expression": np.eye(3), "spot_ids": ["a", "b", "c"]})
    savemat(root / "modality_3_spatial_coords/spatial_coords.mat", {"spatial_coords": [[2, 0], [0, 0], [1, 0]], "spot_ids": ["c", "a", "b"]})
    (root / "modality_2_images/spatial_ground_truth_map.png").write_bytes(b"not histology")
    data = load_dataset("sim", tmp_path)
    np.testing.assert_array_equal(data.coords[:, 0], [0, 1, 2])
    assert data.image is None


@pytest.mark.parametrize("suffix", ["csv", "npy", "mat"])
def test_upload_formats(tmp_path, suffix):
    x = np.arange(12).reshape(4, 3)
    path = tmp_path / f"input.{suffix}"
    if suffix == "csv":
        np.savetxt(path, x, delimiter=",", header="a,b,c", comments="")
    elif suffix == "npy":
        np.save(path, x)
    else:
        savemat(path, {"gene_expression": x})
    np.testing.assert_array_equal(load_matrix(path), x)


def test_validation_rejects_bad_inputs(small):
    with pytest.raises(ValueError, match="K"):
        run(small, k=30)
    with pytest.raises(ValueError, match="No variable features"):
        molecular_view(np.ones((10, 4)))
    with pytest.raises(ValueError, match="NaN"):
        Dataset("bad", [[1, np.nan], [2, 3], [3, 4]], np.zeros((3, 2))).validate()
    with pytest.raises(ValueError, match="aligned"):
        Dataset("bad", np.ones((3, 4)), np.ones((4, 2))).validate()


def test_csv_header_does_not_hide_invalid_first_row(tmp_path):
    path = tmp_path / "coords.csv"
    path.write_text("1,bad\n2,3\n4,5\n")
    with pytest.raises(ValueError, match="numeric"):
        load_matrix(path)


def test_sparse_preprocessing_keeps_rows_and_input_unchanged(small):
    before = small.expression.copy()
    result = molecular_view(small.expression, dimensions=3)
    assert result.shape == (30, 3)
    assert (small.expression != before).nnz == 0
    assert np.isfinite(result).all()


def test_cli_error_status(capsys):
    from cli import main
    assert main(["--dataset", "unknown"]) == 2
    assert "Unknown dataset" in capsys.readouterr().err


def test_empty_cluster_repair_never_empties_donor():
    from src.lmgec_torch import _repair_empty
    g = torch.tensor([0, 0, 0, 1])
    z = torch.tensor([[0.0], [1.0], [4.0], [100.0]])
    f = torch.tensor([[0.0], [100.0], [0.0], [0.0]])
    repaired = _repair_empty(g, z, f, 4)
    assert torch.bincount(repaired, minlength=4).tolist() == [1, 1, 1, 1]
    assert repaired[3] == 1


def test_image_coordinate_check_before_weight_download(tmp_path):
    from PIL import Image
    from src.views import image_view
    path = tmp_path / "tissue.png"
    Image.new("RGB", (20, 20)).save(path)
    with pytest.raises(ValueError, match="outside"):
        image_view(path, np.array([[1, 1], [21, 21]]))
