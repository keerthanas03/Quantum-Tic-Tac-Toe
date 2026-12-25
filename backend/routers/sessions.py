"""Session-scoped REST API router (/games)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status

from backend.game_manager import (
    GameManager,
    SessionAlreadyExistsError,
    SessionNotFoundError,
)
from backend.routers.dependencies import (
    apply_move_for_session,
    get_game_manager,
    get_player_id,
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
    CreateSessionRequest,
    DeleteSessionResponse,
    GameStateResponse,
    MeasurementExperimentRequest,
    MeasurementExperimentResponse,
    MoveRequest,
    NoiseExperimentRequest,
    NoiseExperimentResponse,
    QuantumStateInspectionResponse,
    ReplayEventDetailResponse,
    ReplayStartResponse,
    ReplayTimelineResponse,
    SessionListResponse,
)
from replay_service import ReplayEventNotFoundError, ReplayNotFoundError, ReplayService

router = APIRouter(prefix="/games", tags=["Game Sessions"])


@router.post(
    "",
    response_model=GameStateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_game_session(
    payload: CreateSessionRequest | None = Body(default=None),
    manager: GameManager = Depends(get_game_manager),
    player_id: str = Depends(get_player_id),
) -> dict[str, Any]:
    """Create a new independent Classical or Quantum Tic-Tac-Toe session."""
    custom_id = payload.game_id if payload is not None else None
    mode = payload.mode if payload is not None else "quantum"
    opponent = payload.opponent if payload is not None else "human"
    difficulty = payload.difficulty if payload is not None else "intermediate"
    ai_seed = payload.ai_seed if payload is not None else 42
    try:
        session = manager.create_session(
            game_id=custom_id,
            mode=mode,
            opponent=opponent,
            difficulty=difficulty,
            ai_seed=ai_seed,
            player_id=player_id,
        )
    except SessionAlreadyExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return session.get_state()


@router.get("", response_model=SessionListResponse)
def list_game_sessions(
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """List summaries of all active game sessions."""
    sessions = manager.list_sessions()
    return {"count": len(sessions), "sessions": sessions}


@router.get("/{game_id}", response_model=GameStateResponse)
def get_game_session(
    game_id: str,
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Return the full state of a specific game session."""
    session = resolve_session_or_404(manager, game_id)
    return session.get_state()


@router.post("/{game_id}/reset", response_model=GameStateResponse)
def reset_game_session(
    game_id: str,
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Reset one game session without affecting any other sessions."""
    try:
        session = manager.reset_session(game_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return session.get_state()


@router.post("/{game_id}/move", response_model=GameStateResponse)
def make_session_move(
    game_id: str,
    payload: MoveRequest,
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Validate and apply a classical or quantum move within a specific session."""
    session = resolve_session_or_404(manager, game_id)
    return apply_move_for_session(
        session,
        cell=payload.cell,
        cell_a=payload.cell_a,
        cell_b=payload.cell_b,
    )


@router.get("/{game_id}/circuit", response_model=CircuitResponse)
def get_session_circuit(
    game_id: str,
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Return the Qiskit circuit diagram and metadata for a specific session."""
    session = resolve_session_or_404(manager, game_id)
    try:
        return session.get_circuit_metadata()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{game_id}/quantum-state", response_model=QuantumStateInspectionResponse)
def inspect_session_quantum_state(
    game_id: str,
    qubits: str | None = Query(
        default=None,
        description="Optional comma-separated qubit indices (0-17) for reduced-state inspection.",
    ),
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Return actual Qiskit Statevector or DensityMatrix data for a single session."""
    session = resolve_session_or_404(manager, game_id)
    try:
        return session.inspect_quantum_state(selected_qubits=qubits)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{game_id}/bloch-sphere", response_model=BlochStateResponse)
def get_session_bloch_sphere(
    game_id: str,
    qubit: int = Query(default=0, ge=0, le=17, description="Single qubit index (0-17)."),
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Return single-qubit Bloch coordinates and purity from the reduced density matrix."""
    session = resolve_session_or_404(manager, game_id)
    try:
        return session.get_bloch_sphere_state(qubit_index=qubit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{game_id}/bloch-sphere/gate-demo", response_model=BlochGateDemoResponse)
def simulate_session_bloch_gate_demo(
    game_id: str,
    payload: BlochGateDemoRequest,
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Simulate H/X/Y/Z single-qubit gate evolution in Qiskit for Bloch demonstration."""
    session = resolve_session_or_404(manager, game_id)
    try:
        return session.run_bloch_gate_demo(
            qubit_index=payload.qubit,
            gates=payload.gates,
            base_state=payload.base_state,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{game_id}/circuit-execution", response_model=CircuitExecutionTimelineResponse)
def get_session_circuit_execution(
    game_id: str,
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Return full Qiskit circuit diagram and sequential operation history for a session."""
    session = resolve_session_or_404(manager, game_id)
    try:
        return session.get_circuit_execution_timeline()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get(
    "/{game_id}/circuit-execution/step/{step}",
    response_model=CircuitStepInspectionResponse,
)
def inspect_session_circuit_step(
    game_id: str,
    step: int,
    qubits: str | None = Query(
        default=None,
        description="Optional comma-separated qubit indices for intermediate state inspection.",
    ),
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Return before-and-after Qiskit state for operation `step` in this session."""
    session = resolve_session_or_404(manager, game_id)
    try:
        return session.inspect_circuit_step(step=step, selected_qubits=qubits)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/{game_id}/simulate-measurement",
    response_model=MeasurementExperimentResponse,
)
def simulate_session_measurement(
    game_id: str,
    payload: MeasurementExperimentRequest,
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Run an independent non-mutating repeated-shot Qiskit probability experiment."""
    session = resolve_session_or_404(manager, game_id)
    try:
        return session.run_measurement_experiment(
            qubits=payload.qubits,
            shots=payload.shots,
            basis=payload.basis,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/{game_id}/simulate-noise",
    response_model=NoiseExperimentResponse,
)
def simulate_session_noise(
    game_id: str,
    payload: NoiseExperimentRequest,
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Run an isolated ideal vs noisy Qiskit Kraus-channel experiment."""
    session = resolve_session_or_404(manager, game_id)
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


@router.get("/{game_id}/replay", response_model=ReplayTimelineResponse)
def get_game_replay(
    game_id: str,
    replay_service: ReplayService = Depends(get_replay_service),
) -> dict[str, Any]:
    """Return the immutable ordered replay timeline for a game without altering it."""
    try:
        return replay_service.get_replay(game_id)
    except ReplayNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{game_id}/replay/start", response_model=ReplayStartResponse)
def start_game_replay(
    game_id: str,
    include_quantum_state: bool = Query(default=True),
    replay_service: ReplayService = Depends(get_replay_service),
) -> dict[str, Any]:
    """Replay a recorded game from the beginning (event index 0)."""
    try:
        return replay_service.replay_from_beginning(
            game_id,
            include_quantum_state=include_quantum_state,
        )
    except ReplayNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get(
    "/{game_id}/replay/events/{event_index}",
    response_model=ReplayEventDetailResponse,
)
def get_game_replay_event(
    game_id: str,
    event_index: int,
    include_quantum_state: bool = Query(default=True),
    qubits: str | None = Query(default=None),
    replay_service: ReplayService = Depends(get_replay_service),
) -> dict[str, Any]:
    """Retrieve a single immutable event and its exact historical state snapshot."""
    try:
        return replay_service.get_event(
            game_id,
            event_index=event_index,
            include_quantum_state=include_quantum_state,
            selected_qubits=qubits,
        )
    except ReplayNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ReplayEventNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{game_id}", response_model=DeleteSessionResponse)
def delete_game_session(
    game_id: str,
    manager: GameManager = Depends(get_game_manager),
) -> dict[str, Any]:
    """Delete an active game session."""
    try:
        manager.delete_session(game_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "game_id": game_id,
        "deleted": True,
        "message": f"Game session '{game_id}' deleted.",
    }
