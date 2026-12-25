"""Shared FastAPI dependencies and session action helpers."""

from __future__ import annotations

from typing import Any

from fastapi import Header, HTTPException, Query, Request

from analytics_service import AnalyticsService, normalize_player_id
from backend.game_manager import GameManager, GameSession, SessionNotFoundError
from experiment_studio import ExperimentStudioService
from learning_mode import LearningModeService
from replay_service import ReplayService


def get_game_manager(request: Request) -> GameManager:
    """Retrieve the app-scoped GameManager stored on FastAPI state."""
    return request.app.state.game_manager


def get_replay_service(request: Request) -> ReplayService:
    """Retrieve the app-scoped ReplayService stored on FastAPI state."""
    return request.app.state.replay_service


def get_analytics_service(request: Request) -> AnalyticsService:
    """Retrieve the app-scoped persistent AnalyticsService stored on FastAPI state."""
    return request.app.state.analytics_service


def get_player_id(
    x_player_id: str | None = Header(default=None, alias="X-Player-Id"),
    player_id: str | None = Query(default=None),
) -> str:
    """Resolve and validate the isolated player identifier from header or query parameter."""
    try:
        return normalize_player_id(x_player_id if x_player_id is not None else player_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def get_experiment_studio(request: Request) -> ExperimentStudioService:
    """Retrieve the app-scoped isolated ExperimentStudioService stored on FastAPI state."""
    return request.app.state.experiment_studio


def get_learning_service(request: Request) -> LearningModeService:
    """Retrieve the app-scoped LearningModeService stored on FastAPI state."""
    return request.app.state.learning_service


def resolve_session_or_404(manager: GameManager, game_id: str) -> GameSession:
    """Fetch a game session by ID or raise HTTP 404."""
    try:
        return manager.get_session(game_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def apply_move_for_session(
    session: GameSession,
    cell: int | None = None,
    cell_a: int | None = None,
    cell_b: int | None = None,
) -> dict[str, Any]:
    """Execute a move in a session, mapping domain validation errors to HTTP 400."""
    try:
        return session.make_move(cell=cell, cell_a=cell_a, cell_b=cell_b)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
