"""Isolated REST API router for Quantum Experiment Studio (/experiments)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, status

from backend.routers.dependencies import get_experiment_studio, get_player_id
from backend.schemas import (
    CompareExperimentsRequest,
    CreateExperimentRequest,
    DeleteExperimentResponse,
    ExperimentCompareResponse,
    ExperimentConfigSchema,
    ExperimentDetailResponse,
    ExperimentExecutionResponse,
    ExperimentListResponse,
    ExperimentPreviewResponse,
    UpdateExperimentRequest,
)
from experiment_studio import ExperimentNotFoundError, ExperimentStudioService

router = APIRouter(prefix="/experiments", tags=["Quantum Experiment Studio"])


@router.get("/metadata")
def get_experiment_metadata(
    studio: ExperimentStudioService = Depends(get_experiment_studio),
) -> dict[str, Any]:
    """Return supported gates, initial states, measurement bases, noise channels, and limits."""
    return studio.get_metadata()


@router.post("/preview", response_model=ExperimentPreviewResponse)
def preview_experiment_circuit(
    payload: ExperimentConfigSchema,
    studio: ExperimentStudioService = Depends(get_experiment_studio),
) -> dict[str, Any]:
    """Validate and preview a circuit configuration without executing or saving."""
    try:
        return studio.preview_circuit(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/run", response_model=ExperimentExecutionResponse)
def run_adhoc_experiment(
    payload: ExperimentConfigSchema,
    studio: ExperimentStudioService = Depends(get_experiment_studio),
) -> dict[str, Any]:
    """Execute an isolated quantum circuit experiment immediately without saving."""
    try:
        return studio.run_adhoc(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/compare", response_model=ExperimentCompareResponse)
def compare_saved_experiments(
    payload: CompareExperimentsRequest,
    studio: ExperimentStudioService = Depends(get_experiment_studio),
    player_id: str = Depends(get_player_id),
) -> dict[str, Any]:
    """Compare 2 or more saved quantum experiments side-by-side."""
    try:
        return studio.compare_experiments(payload.experiment_ids, player_id=player_id)
    except ExperimentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("", response_model=ExperimentListResponse)
def list_saved_experiments(
    studio: ExperimentStudioService = Depends(get_experiment_studio),
    player_id: str = Depends(get_player_id),
) -> dict[str, Any]:
    """List all saved Quantum Experiment Studio experiments for the active player."""
    experiments = studio.list_experiments(player_id=player_id)
    return {"count": len(experiments), "experiments": experiments}


@router.post(
    "",
    response_model=ExperimentDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def save_new_experiment(
    payload: CreateExperimentRequest,
    studio: ExperimentStudioService = Depends(get_experiment_studio),
    player_id: str = Depends(get_player_id),
) -> dict[str, Any]:
    """Create and save an isolated quantum experiment (optionally executing immediately)."""
    try:
        return studio.create_experiment(
            name=payload.name,
            description=payload.description,
            raw_config=payload.config.model_dump(),
            execute=payload.execute,
            experiment_id=payload.experiment_id,
            player_id=player_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{experiment_id}", response_model=ExperimentDetailResponse)
def get_saved_experiment(
    experiment_id: str,
    studio: ExperimentStudioService = Depends(get_experiment_studio),
    player_id: str = Depends(get_player_id),
) -> dict[str, Any]:
    """Reopen a saved experiment by ID."""
    try:
        return studio.get_experiment(experiment_id, player_id=player_id)
    except ExperimentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/{experiment_id}", response_model=ExperimentDetailResponse)
def update_saved_experiment(
    experiment_id: str,
    payload: UpdateExperimentRequest,
    studio: ExperimentStudioService = Depends(get_experiment_studio),
    player_id: str = Depends(get_player_id),
) -> dict[str, Any]:
    """Update a saved experiment's name, description, or configuration."""
    try:
        return studio.update_experiment(
            experiment_id=experiment_id,
            name=payload.name,
            description=payload.description,
            raw_config=payload.config.model_dump() if payload.config is not None else None,
            execute=payload.execute,
            player_id=player_id,
        )
    except ExperimentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{experiment_id}/execute", response_model=ExperimentDetailResponse)
def execute_saved_experiment(
    experiment_id: str,
    payload: ExperimentConfigSchema | None = Body(default=None),
    studio: ExperimentStudioService = Depends(get_experiment_studio),
    player_id: str = Depends(get_player_id),
) -> dict[str, Any]:
    """Execute a saved experiment and append the run to its history."""
    try:
        return studio.execute_saved_experiment(
            experiment_id=experiment_id,
            override_config=payload.model_dump() if payload is not None else None,
            player_id=player_id,
        )
    except ExperimentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{experiment_id}", response_model=DeleteExperimentResponse)
def delete_saved_experiment(
    experiment_id: str,
    studio: ExperimentStudioService = Depends(get_experiment_studio),
    player_id: str = Depends(get_player_id),
) -> dict[str, Any]:
    """Delete a saved experiment."""
    try:
        studio.delete_experiment(experiment_id, player_id=player_id)
    except ExperimentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "experiment_id": experiment_id,
        "deleted": True,
        "message": f"Experiment '{experiment_id}' deleted.",
    }
