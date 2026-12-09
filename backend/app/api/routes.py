"""FastAPI route definitions for Spatial LMGEC."""
from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response

from backend.app.schemas.models import (
    ClusteringResultResponse,
    ClusteringRunRequest,
    CustomViewCreateRequest,
    CustomViewInfo,
    DatasetDetail,
    DatasetSummary,
    ElbowRequest,
    ExperimentSummary,
    HealthResponse,
    JobStatusResponse,
    ModalityInfo,
    OptunaRequest,
    PrepareRequest,
    SampleDetail,
    SamplesPage,
)
from backend.app.services.clustering_service import (
    compute_elbow_sync,
    create_custom_view_sync,
    delete_custom_view,
    delete_experiment,
    export_result_bytes,
    get_result,
    list_custom_views,
    list_experiments,
    prepare_views_sync,
    run_clustering_sync,
    run_optuna_sync,
    save_custom_views,
    save_experiment,
)
from backend.app.services.dataset_service import (
    DATASET_CATALOG,
    crop_spot_patch,
    get_dataset_detail,
    get_dataset_image_bytes,
    get_sample_detail,
    list_datasets,
    list_samples,
    register_custom_dataset,
)
from backend.app.workers.job_manager import job_manager

router = APIRouter(prefix="/api")


@router.get("/health", response_model=HealthResponse, tags=["System"])
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        datasets_available=len(DATASET_CATALOG),
        precomputed_available=0,
    )


@router.get("/datasets", response_model=list[DatasetSummary], tags=["Datasets"])
def api_list_datasets() -> list[DatasetSummary]:
    return list_datasets()


@router.post("/datasets/upload", response_model=DatasetSummary, tags=["Datasets"])
async def api_upload_dataset(
    name: str = Form(...),
    expression: UploadFile = File(...),
    coords: UploadFile = File(...),
    image: UploadFile | None = File(default=None),
    image_scale: float = Form(default=1.0),
) -> DatasetSummary:
    try:
        expr_bytes = await expression.read()
        coords_bytes = await coords.read()
        img_bytes = await image.read() if image is not None else None
        return register_custom_dataset(
            name=name,
            expression_bytes=expr_bytes,
            expression_filename=expression.filename or "expression.mat",
            coords_bytes=coords_bytes,
            coords_filename=coords.filename or "coords.mat",
            image_bytes=img_bytes,
            image_scale=image_scale,
        )
    except (ValueError, OSError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/datasets/{dataset_id}/views", response_model=list[CustomViewInfo], tags=["Views"])
def api_list_custom_views(dataset_id: str) -> list[CustomViewInfo]:
    try:
        get_dataset_detail(dataset_id)
        return list_custom_views(dataset_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/datasets/{dataset_id}/views", response_model=JobStatusResponse, tags=["Views"])
def api_create_custom_view(dataset_id: str, req: CustomViewCreateRequest) -> JobStatusResponse:
    try:
        get_dataset_detail(dataset_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    rec = job_manager.submit("create_view", create_custom_view_sync, dataset_id, req)
    return JobStatusResponse(
        job_id=rec.job_id,
        job_type=rec.job_type,
        status=rec.status,  # type: ignore[arg-type]
        message=rec.message,
    )


@router.post("/datasets/{dataset_id}/views/save", response_model=list[CustomViewInfo], tags=["Views"])
def api_save_custom_views(dataset_id: str) -> list[CustomViewInfo]:
    try:
        get_dataset_detail(dataset_id)
        return save_custom_views(dataset_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/datasets/{dataset_id}/views/{view_name}/save", response_model=list[CustomViewInfo], tags=["Views"])
def api_save_single_custom_view(dataset_id: str, view_name: str) -> list[CustomViewInfo]:
    try:
        get_dataset_detail(dataset_id)
        return save_custom_views(dataset_id, view_name=view_name)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/datasets/{dataset_id}/views/{view_name}", response_model=list[CustomViewInfo], tags=["Views"])
def api_delete_custom_view(dataset_id: str, view_name: str) -> list[CustomViewInfo]:
    try:
        get_dataset_detail(dataset_id)
        return delete_custom_view(dataset_id, view_name)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/datasets/{dataset_id}", response_model=DatasetDetail, tags=["Datasets"])
def api_get_dataset(dataset_id: str) -> DatasetDetail:
    try:
        return get_dataset_detail(dataset_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/datasets/{dataset_id}/modalities", response_model=list[ModalityInfo], tags=["Datasets"])
def api_get_modalities(dataset_id: str) -> list[ModalityInfo]:
    try:
        return get_dataset_detail(dataset_id).modalities
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/datasets/{dataset_id}/image", tags=["Datasets"])
def api_get_dataset_image(
    dataset_id: str, variant: str = Query(default="lowres", pattern="^(lowres|hires|overview)$")
) -> Response:
    try:
        content = get_dataset_image_bytes(dataset_id, variant=variant)
        return Response(content=content, media_type="image/png")
    except (KeyError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/datasets/{dataset_id}/samples", response_model=SamplesPage, tags=["Samples"])
def api_list_samples(
    dataset_id: str,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    search: str = Query(default=""),
) -> SamplesPage:
    try:
        return list_samples(dataset_id, offset=offset, limit=limit, search=search)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/samples/{dataset_id}/{sample_id}", response_model=SampleDetail, tags=["Samples"])
def api_get_sample(dataset_id: str, sample_id: str) -> SampleDetail:
    try:
        return get_sample_detail(dataset_id, sample_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/datasets/{dataset_id}/sample-patch/{sample_id}", tags=["Samples"])
def api_get_sample_patch(
    dataset_id: str, sample_id: str, radius: int = Query(default=48, ge=8, le=256)
) -> Response:
    try:
        png_bytes = crop_spot_patch(dataset_id, sample_id, radius=radius)
        return Response(content=png_bytes, media_type="image/png")
    except (KeyError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/datasets/{dataset_id}/prepare", response_model=JobStatusResponse, tags=["Clustering"])
def api_prepare_views(dataset_id: str, req: PrepareRequest) -> JobStatusResponse:
    try:
        get_dataset_detail(dataset_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    rec = job_manager.submit("prepare_views", prepare_views_sync, dataset_id, req)
    return JobStatusResponse(
        job_id=rec.job_id,
        job_type=rec.job_type,
        status=rec.status,  # type: ignore[arg-type]
        message=rec.message,
    )


@router.post("/clustering/run", response_model=JobStatusResponse, tags=["Clustering"])
def api_run_clustering(req: ClusteringRunRequest) -> JobStatusResponse:
    try:
        get_dataset_detail(req.dataset_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    rec = job_manager.submit("clustering", run_clustering_sync, req)
    return JobStatusResponse(
        job_id=rec.job_id,
        job_type=rec.job_type,
        status=rec.status,  # type: ignore[arg-type]
        message=rec.message,
    )


@router.get("/jobs/{job_id}", response_model=JobStatusResponse, tags=["Jobs"])
def api_get_job(job_id: str) -> JobStatusResponse:
    rec = job_manager.get(job_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Job {job_id!r} not found.")
    return JobStatusResponse(
        job_id=rec.job_id,
        job_type=rec.job_type,
        status=rec.status,  # type: ignore[arg-type]
        message=rec.message,
        result_id=rec.result_id,
        data=rec.data,
        error=rec.error,
    )


@router.get("/results/{result_id}", response_model=ClusteringResultResponse, tags=["Results"])
def api_get_result(result_id: str) -> ClusteringResultResponse:
    try:
        return get_result(result_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/results/{result_id}/save", response_model=ClusteringResultResponse, tags=["Results"])
def api_save_result(result_id: str) -> ClusteringResultResponse:
    try:
        return save_experiment(result_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/results/{result_id}", response_model=list[ExperimentSummary], tags=["Results"])
def api_delete_result(result_id: str) -> list[ExperimentSummary]:
    return delete_experiment(result_id)


@router.get("/results/{result_id}/export/{fmt}", tags=["Results"])
def api_export_result(result_id: str, fmt: str) -> Response:
    try:
        content, media_type, filename = export_result_bytes(result_id, fmt)
        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/experiments", response_model=list[ExperimentSummary], tags=["Experiments"])
def api_list_experiments() -> list[ExperimentSummary]:
    return list_experiments()


@router.post("/research/elbow", response_model=JobStatusResponse, tags=["Research"])
def api_elbow(req: ElbowRequest) -> JobStatusResponse:
    rec = job_manager.submit("elbow", compute_elbow_sync, req)
    return JobStatusResponse(
        job_id=rec.job_id,
        job_type=rec.job_type,
        status=rec.status,  # type: ignore[arg-type]
        message=rec.message,
    )


@router.post("/research/optuna", response_model=JobStatusResponse, tags=["Research"])
def api_optuna(req: OptunaRequest) -> JobStatusResponse:
    rec = job_manager.submit("optuna", run_optuna_sync, req)
    return JobStatusResponse(
        job_id=rec.job_id,
        job_type=rec.job_type,
        status=rec.status,  # type: ignore[arg-type]
        message=rec.message,
    )
