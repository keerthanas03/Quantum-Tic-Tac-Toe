"""Health-check router."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from backend.game_manager import GameManager
from backend.routers.dependencies import get_game_manager
from backend.schemas import HealthResponse

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    request: Request,
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Return service status, environment mode, and active session count."""
    return {
        "status": "ok",
        "environment": request.app.state.settings.app_env,
        "active_sessions": manager.count_sessions(),
    }
