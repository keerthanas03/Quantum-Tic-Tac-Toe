"""Backward-compatible single-session endpoints backed by GameManager."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.game_manager import GameManager, GameSession
from backend.routers.dependencies import (
    apply_move_for_session,
    get_game_manager,
    get_replay_service,
    resolve_session_or_404,
)
from backend.schemas import (
    BlochGateDemoRequest,
    BlochGateDemoResponse,
    BlochStateResponse,
    CircuitExecutionTimelineResponse,
    CircuitResponse,
    CircuitStepInspectionResponse,
    GameStateResponse,
    MeasurementExperimentRequest,
    MeasurementExperimentResponse,
    MoveRequest,
    NoiseExperimentRequest,
    NoiseExperimentResponse,
    QuantumStateInspectionResponse,
    ReplayEventDetailResponse,
    ReplayListResponse,
    ReplayStartResponse,
    ReplayTimelineResponse,
)
from replay_service import ReplayEventNotFoundError, ReplayNotFoundError, ReplayService

router = APIRouter(tags=["Legacy Default Session"])


def _resolve_target_session(manager: GameManager, game_id: str | None) -> GameSession:
    if game_id is not None:
        return resolve_session_or_404(manager, game_id)
    return manager.get_or_create_default_session()


@router.post("/new-game", response_model=GameStateResponse)
def new_game(
    game_id: str | None = Query(default=None),
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Reset the default (or specified) game session."""
    session = _resolve_target_session(manager, game_id)
    return session.reset()


@router.get("/state", response_model=GameStateResponse)
def get_state(
    game_id: str | None = Query(default=None),
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Return the state of the default (or specified) game session."""
    session = _resolve_target_session(manager, game_id)
    return session.get_state()


@router.post("/move", response_model=GameStateResponse)
def make_move(
    payload: MoveRequest,
    game_id: str | None = Query(default=None),
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Apply a move to the default (or specified) game session."""
    session = _resolve_target_session(manager, game_id)
    return apply_move_for_session(
        session,
        cell=payload.cell,
        cell_a=payload.cell_a,
        cell_b=payload.cell_b,
    )


@router.get("/circuit", response_model=CircuitResponse)
def get_circuit(
    game_id: str | None = Query(default=None),
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Return the Qiskit circuit diagram for the default (or specified) session."""
    session = _resolve_target_session(manager, game_id)
    try:
        return session.get_circuit_metadata()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/quantum-state", response_model=QuantumStateInspectionResponse)
def get_quantum_state(
    game_id: str | None = Query(default=None),
    qubits: str | None = Query(default=None),
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Return the Qiskit quantum state inspection for the default (or specified) session."""
    session = _resolve_target_session(manager, game_id)
    try:
        return session.inspect_quantum_state(selected_qubits=qubits)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/bloch-sphere", response_model=BlochStateResponse)
def get_bloch_sphere(
    game_id: str | None = Query(default=None),
    qubit: int = Query(default=0, ge=0, le=17),
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Return single-qubit Bloch coordinates and purity for the default (or specified) session."""
    session = _resolve_target_session(manager, game_id)
    try:
        return session.get_bloch_sphere_state(qubit_index=qubit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/bloch-sphere/gate-demo", response_model=BlochGateDemoResponse)
def post_bloch_gate_demo(
    payload: BlochGateDemoRequest,
    game_id: str | None = Query(default=None),
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Simulate H/X/Y/Z single-qubit gate demonstration for the default (or specified) session."""
    session = _resolve_target_session(manager, game_id)
    try:
        return session.run_bloch_gate_demo(
            qubit_index=payload.qubit,
            gates=payload.gates,
            base_state=payload.base_state,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/circuit-execution", response_model=CircuitExecutionTimelineResponse)
def get_circuit_execution(
    game_id: str | None = Query(default=None),
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Return full circuit and sequential operation history for the default/specified session."""
    session = _resolve_target_session(manager, game_id)
    try:
        return session.get_circuit_execution_timeline()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/circuit-execution/step/{step}", response_model=CircuitStepInspectionResponse)
def get_circuit_execution_step(
    step: int,
    game_id: str | None = Query(default=None),
    qubits: str | None = Query(default=None),
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Return before-and-after Qiskit states for step `step` in the default/specified session."""
    session = _resolve_target_session(manager, game_id)
    try:
        return session.inspect_circuit_step(step=step, selected_qubits=qubits)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/simulate-measurement", response_model=MeasurementExperimentResponse)
def post_simulate_measurement(
    payload: MeasurementExperimentRequest,
    game_id: str | None = Query(default=None),
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Run a non-mutating repeated-shot Qiskit probability experiment."""
    session = _resolve_target_session(manager, game_id)
    try:
        return session.run_measurement_experiment(
            qubits=payload.qubits,
            shots=payload.shots,
            basis=payload.basis,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/simulate-noise", response_model=NoiseExperimentResponse)
def post_simulate_noise(
    payload: NoiseExperimentRequest,
    game_id: str | None = Query(default=None),
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Run an isolated ideal vs noisy Qiskit Kraus-channel experiment."""
    session = _resolve_target_session(manager, game_id)
    try:
        return session.run_noise_experiment(
            channel=payload.channel,
            probability=payload.probability,
            qubits=payload.qubits,
            bloch_qubit=payload.bloch_qubit,
            shots=payload.shots,
            seed=payload.seed,
            source=payload.source,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/replays", response_model=ReplayListResponse)
def list_replays(
    replay_service: ReplayService = Depends(get_replay_service),
) -> dict[str, Any]:
    """List all recorded game replay timelines (sessions and rooms)."""
    replays = replay_service.list_games()
    return {"count": len(replays), "replays": replays}


@router.get("/replay", response_model=ReplayTimelineResponse)
def get_default_replay(
    game_id: str | None = Query(default=None),
    manager: GameManager = Depends(get_game_manager),
    replay_service: ReplayService = Depends(get_replay_service),
) -> dict[str, Any]:
    """Return the immutable replay timeline for the default or specified game session."""
    target_id = game_id
    if target_id is None:
        target_id = manager.get_or_create_default_session().game_id
    try:
        return replay_service.get_replay(target_id)
    except ReplayNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/replay/start", response_model=ReplayStartResponse)
def start_default_replay(
    game_id: str | None = Query(default=None),
    include_quantum_state: bool = Query(default=True),
    manager: GameManager = Depends(get_game_manager),
    replay_service: ReplayService = Depends(get_replay_service),
) -> dict[str, Any]:
    """Replay the default or specified game session starting from event 0."""
    target_id = game_id
    if target_id is None:
        target_id = manager.get_or_create_default_session().game_id
    try:
        return replay_service.replay_from_beginning(
            target_id,
            include_quantum_state=include_quantum_state,
        )
    except ReplayNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/replay/events/{event_index}", response_model=ReplayEventDetailResponse)
def get_default_replay_event(
    event_index: int,
    game_id: str | None = Query(default=None),
    include_quantum_state: bool = Query(default=True),
    qubits: str | None = Query(default=None),
    manager: GameManager = Depends(get_game_manager),
    replay_service: ReplayService = Depends(get_replay_service),
) -> dict[str, Any]:
    """Retrieve a single immutable event and its historical state for the default/specified session."""
    target_id = game_id
    if target_id is None:
        target_id = manager.get_or_create_default_session().game_id
    try:
        return replay_service.get_event(
            target_id,
            event_index=event_index,
            include_quantum_state=include_quantum_state,
            selected_qubits=qubits,
        )
    except (ReplayNotFoundError, ReplayEventNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
