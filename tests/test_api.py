"""Focused API tests verifying FastAPI schemas, dataset loading, and async clustering."""
import time
from fastapi.testclient import TestClient

from backend.app.main import app

client = TestClient(app)


def _wait_for_job(job_id: str, timeout: float = 45.0) -> dict:
    deadline = time.monotonic() + timeout
    last = {}
    while time.monotonic() < deadline:
        last = client.get(f"/api/jobs/{job_id}").json()
        if last["status"] in {"completed", "failed"}:
            return last
        time.sleep(0.15)
    return last


def test_health_and_datasets():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["datasets_available"] >= 1

    ds_resp = client.get("/api/datasets")
    assert ds_resp.status_code == 200
    datasets = ds_resp.json()
    ids = {d["id"] for d in datasets}
    assert {"hln", "mouse_brain", "spots_spleen", "stereo_cite_seq_thymus", "simulation"}.issubset(ids)


def test_benchmark_catalog_uses_mat_headers(monkeypatch):
    from backend.app.services import dataset_service

    def unexpected_load(dataset_id):
        raise AssertionError(f"Catalog loaded raw data for {dataset_id}")

    dataset_service._benchmark_summary.cache_clear()
    monkeypatch.setattr(dataset_service, "get_dataset", unexpected_load)
    try:
        response = client.get("/api/datasets")
        mouse = next(item for item in response.json() if item["id"] == "mouse_brain")
        assert mouse["n_spots"] == 9196
        assert mouse["n_reference_classes"] == 14
        assert any(mod["shape"] == [9196, 121068] for mod in mouse["modalities"])
    finally:
        dataset_service._benchmark_summary.cache_clear()


def test_dataset_detail_and_samples():
    detail = client.get("/api/datasets/simulation")
    assert detail.status_code == 200
    data = detail.json()
    assert data["n_spots"] == 1296
    assert data["has_reference_labels"] is True
    assert data["n_reference_classes"] == 5

    samples = client.get("/api/datasets/simulation/samples?offset=0&limit=10")
    assert samples.status_code == 200
    page = samples.json()
    assert len(page["items"]) == 10
    first_id = page["items"][0]["spot_id"]

    spot = client.get(f"/api/samples/simulation/{first_id}")
    assert spot.status_code == 200
    spot_data = spot.json()
    assert spot_data["spot_id"] == first_id
    assert len(spot_data["top_rna_features"]) > 0


def test_async_prepare_and_clustering_simulation():
    prep_resp = client.post(
        "/api/datasets/simulation/prepare",
        json={"dimensions": 16, "max_features": 500, "neighbors": 6, "graph_type": "knn", "seed": 0},
    )
    assert prep_resp.status_code == 200
    prep_job_id = prep_resp.json()["job_id"]

    for _ in range(40):
        status = client.get(f"/api/jobs/{prep_job_id}").json()
        if status["status"] in {"completed", "failed"}:
            break
        time.sleep(0.15)
    assert status["status"] == "completed"
    view_names = [v["name"] for v in status["data"]["views"]]
    assert "X1" in view_names and "H1" in view_names

    run_resp = client.post(
        "/api/clustering/run",
        json={
            "dataset_id": "simulation",
            "k": 5,
            "selected_views": ["X1", "X_adt", "H1", "H_adt"],
            "dimensions": 16,
            "max_features": 500,
            "neighbors": 6,
            "seed": 0,
        },
    )
    assert run_resp.status_code == 200
    run_job_id = run_resp.json()["job_id"]

    for _ in range(150):
        r_status = client.get(f"/api/jobs/{run_job_id}").json()
        if r_status["status"] in {"completed", "failed"}:
            break
        time.sleep(0.2)
    assert r_status["status"] == "completed"
    result_id = r_status["result_id"]

    res = client.get(f"/api/results/{result_id}")
    assert res.status_code == 200
    payload = res.json()
    assert payload["n_spots"] == 1296
    assert payload["k"] == 5
    assert len(payload["labels"]) == 1296
    assert len(payload["tsne_coords"]) == 1296
    assert len(payload["umap_coords"]) == 1296
    assert payload["metrics"]["nmi"] is not None
    assert len(payload["cluster_color_indices"]) == 5
    assert len(payload["matched_reference_labels"]) > 0

    csv_resp = client.get(f"/api/results/{result_id}/export/csv")
    assert csv_resp.status_code == 200
    assert "spot_id,cluster" in csv_resp.text


def test_custom_views_create_save_cluster_and_delete():
    create_resp = client.post(
        "/api/datasets/simulation/views",
        json={
            "name": "My_RNA_View",
            "source": "rna",
            "dimensions": 16,
            "max_features": 500,
            "normalization": "auto",
            "apply_graph": True,
            "graph_type": "knn",
            "neighbors": 6,
            "seed": 0,
        },
    )
    assert create_resp.status_code == 200
    job_id = create_resp.json()["job_id"]
    for _ in range(40):
        st = client.get(f"/api/jobs/{job_id}").json()
        if st["status"] in {"completed", "failed"}:
            break
        time.sleep(0.1)
    assert st["status"] == "completed"
    assert st["data"]["name"] == "My_RNA_View"

    save_resp = client.post("/api/datasets/simulation/views/save")
    assert save_resp.status_code == 200
    assert any(v["name"] == "My_RNA_View" and v["saved_to_disk"] for v in save_resp.json())

    run_resp = client.post(
        "/api/clustering/run",
        json={
            "dataset_id": "simulation",
            "k": 5,
            "selected_views": ["My_RNA_View"],
            "temperature": 10.0,
            "max_iter": 15,
            "tolerance": 1e-6,
            "seed": 0,
        },
    )
    assert run_resp.status_code == 200
    rjob = run_resp.json()["job_id"]
    rst = _wait_for_job(rjob)
    assert rst["status"] == "completed"

    del_resp = client.delete("/api/datasets/simulation/views/My_RNA_View")
    assert del_resp.status_code == 200
    assert not any(v["name"] == "My_RNA_View" for v in del_resp.json())


def test_graph_as_view_and_beta_self_loop():
    g_resp = client.post(
        "/api/datasets/simulation/views",
        json={
            "name": "Graph_Only_View",
            "source": "graph",
            "base_view": None,
            "dimensions": 16,
            "graph_type": "knn",
            "neighbors": 6,
            "beta": 0.5,
            "seed": 0,
        },
    )
    assert g_resp.status_code == 200
    job_id = g_resp.json()["job_id"]
    for _ in range(40):
        st = client.get(f"/api/jobs/{job_id}").json()
        if st["status"] in {"completed", "failed"}:
            break
        time.sleep(0.1)
    assert st["status"] == "completed"
    assert st["data"]["name"] == "Graph_Only_View"

    run_resp = client.post(
        "/api/clustering/run",
        json={
            "dataset_id": "simulation",
            "k": 5,
            "selected_views": ["Graph_Only_View"],
            "temperature": 10.0,
            "beta": 2.0,
            "max_iter": 10,
            "tolerance": 1e-6,
            "seed": 0,
        },
    )
    assert run_resp.status_code == 200
    rjob = run_resp.json()["job_id"]
    rst = _wait_for_job(rjob)
    assert rst["status"] == "completed"
    client.delete("/api/datasets/simulation/views/Graph_Only_View")


def test_multi_run_robustness_random_seed():
    run_resp = client.post(
        "/api/clustering/run",
        json={
            "dataset_id": "simulation",
            "k": 5,
            "selected_views": ["X1", "H1"],
            "dimensions": 16,
            "max_features": 500,
            "neighbors": 6,
            "seed": None,
            "n_runs": 3,
        },
    )
    assert run_resp.status_code == 200
    st = _wait_for_job(run_resp.json()["job_id"])
    assert st["status"] == "completed"
    res = client.get(f"/api/results/{st['result_id']}").json()
    assert res["n_runs"] == 3
    assert res["metrics_std"]["silhouette"] is not None
    assert res["metrics_std"]["nmi"] is not None
