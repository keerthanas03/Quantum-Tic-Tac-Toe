"""Beginner Quantum Learning Mode API router (/learning)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException

from backend.routers.dependencies import get_learning_service
from backend.schemas import (
    LearningModuleDetailResponse,
    LearningModuleListResponse,
    LearningProgressSchema,
    LearningQuizRequest,
    LearningQuizResponse,
    LearningRunRequest,
    LearningRunResponse,
)
from learning_mode import LearningModeService, LessonNotFoundError

router = APIRouter(prefix="/learning", tags=["Quantum Learning Mode"])


@router.get("/modules", response_model=LearningModuleListResponse)
def list_learning_modules(
    service: LearningModeService = Depends(get_learning_service),
) -> dict[str, Any]:
    """Return all 10 interactive Quantum Learning modules and learner progress."""
    return service.list_modules()


@router.get("/modules/{lesson_id}", response_model=LearningModuleDetailResponse)
def get_learning_module(
    lesson_id: str,
    service: LearningModeService = Depends(get_learning_service),
) -> dict[str, Any]:
    """Return one lesson's content and live initial Qiskit demonstration."""
    try:
        return service.get_module(lesson_id)
    except LessonNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/modules/{lesson_id}/run", response_model=LearningRunResponse)
def run_learning_experiment(
    lesson_id: str,
    payload: LearningRunRequest | None = Body(default=None),
    service: LearningModeService = Depends(get_learning_service),
) -> dict[str, Any]:
    """Execute a lesson's interactive experiment using the real Qiskit simulation engine."""
    option_id = payload.option_id if payload is not None else None
    shots = payload.shots if payload is not None else None
    noise_prob = payload.noise_probability if payload is not None else None
    try:
        return service.run_lesson_experiment(
            lesson_id=lesson_id,
            option_id=option_id,
            shots_override=shots,
            noise_probability_override=noise_prob,
        )
    except LessonNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/modules/{lesson_id}/quiz", response_model=LearningQuizResponse)
def submit_learning_quiz(
    lesson_id: str,
    payload: LearningQuizRequest,
    service: LearningModeService = Depends(get_learning_service),
) -> dict[str, Any]:
    """Grade a lesson's knowledge-check question and update progress & quiz score."""
    try:
        return service.submit_quiz_answer(lesson_id, payload.selected_index)
    except LessonNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/progress/reset", response_model=LearningProgressSchema)
def reset_learning_progress(
    service: LearningModeService = Depends(get_learning_service),
) -> dict[str, Any]:
    """Reset lesson completion and quiz score tracking."""
    return service.reset_progress()
