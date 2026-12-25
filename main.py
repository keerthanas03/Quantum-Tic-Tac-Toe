"""FastAPI application factory for Quantum Tic-Tac-Toe."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from analytics_service import AnalyticsService
from backend.config import Settings, load_settings
from backend.game_manager import GameManager
from backend.routers import (
    analytics,
    experiments,
    health,
    learning,
    legacy,
    rooms,
    sessions,
)
from experiment_studio import ExperimentStudioService
from learning_mode import LearningModeService
from replay_service import ReplayService
from room_manager import RoomManager
from websocket_manager import WebSocketManager


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application with isolated session state."""
    resolved_settings = settings or load_settings()
    analytics_service = AnalyticsService(resolved_settings.analytics_db_path)
    replay_service = ReplayService()
    experiment_studio = ExperimentStudioService(analytics_service=analytics_service)
    learning_service = LearningModeService()

    application = FastAPI(
        title="Quantum Tic-Tac-Toe API",
        description="Session-isolated Quantum Tic-Tac-Toe backend using Qiskit v2.x and NetworkX.",
        version="2.0.0",
    )

    application.state.settings = resolved_settings
    application.state.analytics_service = analytics_service
    application.state.replay_service = replay_service
    application.state.experiment_studio = experiment_studio
    application.state.learning_service = learning_service
    application.state.game_manager = GameManager(
        replay_service=replay_service,
        analytics_service=analytics_service,
    )
    application.state.room_manager = RoomManager(
        replay_service=replay_service,
        analytics_service=analytics_service,
    )
    application.state.ws_manager = WebSocketManager()

    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=resolved_settings.cors_allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(health.router)
    application.include_router(sessions.router)
    application.include_router(rooms.router)
    application.include_router(experiments.router)
    application.include_router(learning.router)
    application.include_router(analytics.router)
    application.include_router(legacy.router)

    return application


app = create_app()
