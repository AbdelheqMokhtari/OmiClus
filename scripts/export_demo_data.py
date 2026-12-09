"""Export real precomputed LMGEC runs, dataset metadata, and tissue previews for Static Demo Mode."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.schemas.models import ClusteringRunRequest, PrepareRequest
from backend.app.services.clustering_service import (
    _PREP_CACHE,
    _RESULT_CACHE,
    _prep_key,
    prepare_views_sync,
    run_clustering_sync,
)
from backend.app.services.dataset_service import (
    DATASET_CATALOG,
    get_dataset,
    get_dataset_detail,
    get_sample_detail,
    list_datasets,
)
from src.data import DEFAULT_DATA_ROOT

OUT_DIR = ROOT / "frontend" / "public" / "demo-data"


def export_all() -> None:
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    (OUT_DIR / "datasets").mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "results").mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "images").mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "samples").mkdir(parents=True, exist_ok=True)

    summaries = [d.model_dump() for d in list_datasets()]
    (OUT_DIR / "datasets.json").write_text(json.dumps(summaries, indent=2), encoding="utf-8")

    experiments_index = []

    for summary in summaries:
        ds_id = summary["id"]
        print(f"[export] Processing dataset: {ds_id}")
        detail = get_dataset_detail(ds_id).model_dump()
        (OUT_DIR / "datasets" / f"{ds_id}.json").write_text(json.dumps(detail), encoding="utf-8")

        # Export compressed/lowres tissue image if available
        folder = Path(DEFAULT_DATA_ROOT) / ds_id
        lowres = folder / "modality_2_images" / "lowres.png"
        hires = folder / "modality_2_images" / "hires.png"
        src_img = lowres if lowres.exists() else (hires if hires.exists() else None)
        if src_img is not None:
            shutil.copy2(src_img, OUT_DIR / "images" / f"{ds_id}.png")

        # Export first 250 spot details per dataset for instant static sample inspection
        ds = get_dataset(ds_id)
        sample_profiles = {}
        for sid in ds.spot_ids[:250]:
            s_str = str(sid)
            s_det = get_sample_detail(ds_id, s_str).model_dump()
            s_det["image_patch_url"] = None
            sample_profiles[s_str] = s_det
        (OUT_DIR / "samples" / f"{ds_id}.json").write_text(json.dumps(sample_profiles), encoding="utf-8")

        # Prepare molecular + spatial views for fast, reliable static export
        prep_cfg = PrepareRequest(dimensions=32, max_features=2000, neighbors=6, graph_type="knn", seed=0)
        prepare_views_sync(ds_id, prep_cfg, selection="molecular")
        prep = _PREP_CACHE[(*_prep_key(ds_id, prep_cfg), "molecular")]
        available = list(prep.views.keys())

        # Build representative single-view vs multi-view configurations for Multi-View Comparison
        configs: list[tuple[str, list[str]]] = [("RNA (X1)", ["X1"])]
        if "X_adt" in available:
            configs.append(("ADT (X_adt)", ["X_adt"]))
        if "X_atac" in available:
            configs.append(("ATAC (X_atac)", ["X_atac"]))
        if "H1" in available:
            configs.append(("Spatial RNA (H1)", ["H1"]))
        molecular_views = [v for v in available if v not in {"X2", "H2"}]
        configs.append(("Multi-View LMGEC", molecular_views))

        k_val = int(DATASET_CATALOG[ds_id]["default_k"])
        for label_name, view_list in configs:
            req = ClusteringRunRequest(
                dataset_id=ds_id,
                k=k_val,
                selected_views=view_list,
                dimensions=32,
                max_features=2000,
                neighbors=6,
                graph_type="knn",
                seed=0,
            )
            out = run_clustering_sync(req)
            rid = out["result_id"]
            cached = _RESULT_CACHE[rid].response
            cached.is_precomputed = True
            cached.title = f"{DATASET_CATALOG[ds_id]['title']} · {label_name}"
            # Make deterministic static result_id
            safe_tag = label_name.lower().replace(" ", "_").replace("(", "").replace(")", "")
            static_id = f"demo_{ds_id}_{safe_tag}"
            cached.result_id = static_id

            (OUT_DIR / "results" / f"{static_id}.json").write_text(
                cached.model_dump_json(), encoding="utf-8"
            )
            experiments_index.append(
                {
                    "result_id": static_id,
                    "dataset_id": ds_id,
                    "title": cached.title,
                    "is_precomputed": True,
                    "selection": ",".join(cached.views),
                    "views": cached.views,
                    "k": cached.k,
                    "n_spots": cached.n_spots,
                    "metrics": cached.metrics,
                    "weights": cached.weights,
                    "elapsed_seconds": cached.elapsed_seconds,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )
            print(f"  -> {static_id} (views={cached.views}, time={cached.elapsed_seconds}s)")

    (OUT_DIR / "experiments.json").write_text(json.dumps(experiments_index, indent=2), encoding="utf-8")
    print(f"[export] Done! Exported {len(experiments_index)} real precomputed experiments to {OUT_DIR}")


if __name__ == "__main__":
    export_all()
