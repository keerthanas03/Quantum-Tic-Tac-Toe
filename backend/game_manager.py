"""Session manager isolating independent Classical and Quantum Tic-Tac-Toe games."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import threading
from typing import Any, Literal
from uuid import uuid4

from analytics_service import AnalyticsService, normalize_player_id
from bloch_sphere import get_qubit_bloch_state, run_bloch_gate_demo
from circuit_executor import get_circuit_execution_timeline, inspect_execution_step
from classical_engine import ClassicalTicTacToeEngine
from noise_simulator import run_session_noise_experiment
from quantum_ai import AIDifficulty, QuantumAI
from quantum_engine import QuantumTicTacToeEngine
from replay_service import ReplayService
from state_inspector import inspect_game_session_state

DEFAULT_SESSION_ID = "default"
GameMode = Literal["quantum", "classical"]
OpponentType = Literal["human", "ai"]


class SessionNotFoundError(KeyError):
    """Raised when a requested game session ID does not exist."""


class SessionAlreadyExistsError(ValueError):
    """Raised when attempting to create a session with an ID already in use."""


class ClassicalModeUnsupportedError(ValueError):
    """Raised when a quantum-only inspection or circuit endpoint is called on a classical game."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _build_engine(
    mode: GameMode,
    replay_service: ReplayService | None = None,
    game_id: str | None = None,
    opponent: OpponentType = "human",
    difficulty: AIDifficulty = "intermediate",
) -> QuantumTicTacToeEngine | ClassicalTicTacToeEngine:
    if mode == "classical":
        return ClassicalTicTacToeEngine(
            replay_service=replay_service,
            game_id=game_id,
            opponent=opponent,
            difficulty=difficulty,
        )
    if mode == "quantum":
        return QuantumTicTacToeEngine(
            replay_service=replay_service,
            game_id=game_id,
            opponent=opponent,
            difficulty=difficulty,
        )
    raise ValueError(f"Unsupported game mode '{mode}'.")


@dataclass
class GameSession:
    """Isolated container holding one game's mode, opponent, engine, timestamps, and lock."""

    game_id: str
    mode: GameMode = "quantum"
    opponent: OpponentType = "human"
    difficulty: AIDifficulty = "intermediate"
    ai_seed: int | None = 42
    player_id: str = "default"
    is_multiplayer: bool = False
    player_symbol: str = "X"
    replay_service: ReplayService | None = None
    analytics_service: AnalyticsService | None = None
    match_uid: str = field(default_factory=lambda: uuid4().hex)
    engine: QuantumTicTacToeEngine | ClassicalTicTacToeEngine = field(init=False)
    created_at: datetime = field(default_factory=_utc_now)
    updated_at: datetime = field(default_factory=_utc_now)
    last_ai_move: dict[str, Any] | None = None
    lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    def __post_init__(self) -> None:
        self.player_id = normalize_player_id(self.player_id)
        if self.replay_service is None:
            self.replay_service = ReplayService()
        self.engine = _build_engine(
            self.mode,
            replay_service=self.replay_service,
            game_id=self.game_id,
            opponent=self.opponent,
            difficulty=self.difficulty,
        )

    def _sync_analytics(self) -> None:
        """Persist current non-duplicate match progress/completion to SQLite analytics."""
        if self.analytics_service is None or self.is_multiplayer:
            return
        self.analytics_service.record_game_state(
            match_uid=self.match_uid,
            game_id=self.game_id,
            player_id=self.player_id,
            mode=self.mode,
            opponent=self.opponent,
            is_multiplayer=False,
            player_symbol=self.player_symbol,
            move_count=self.engine.move_count,
            winner=self.engine.winner,
            measurement_results_count=len(getattr(self.engine, "measurement_results", [])),
            created_at=self.created_at,
        )

    def _require_quantum(self) -> QuantumTicTacToeEngine:
        if self.mode != "quantum" or not isinstance(self.engine, QuantumTicTacToeEngine):
            raise ClassicalModeUnsupportedError(
                "Quantum circuit and state inspection are not available in Classical Tic-Tac-Toe mode."
            )
        return self.engine

    def _attach_session_fields(
        self,
        state: dict[str, Any],
        ai_move: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        state["game_id"] = self.game_id
        state["mode"] = self.mode
        state["opponent"] = self.opponent
        state["difficulty"] = self.difficulty
        state["ai_move"] = ai_move if ai_move is not None else self.last_ai_move
        return state

    def get_state(self) -> dict[str, Any]:
        """Return serialized engine state tagged with this session's game_id and mode."""
        with self.lock:
            return self._attach_session_fields(self.engine.get_state())

    def make_move(
        self,
        cell: int | None = None,
        cell_a: int | None = None,
        cell_b: int | None = None,
    ) -> dict[str, Any]:
        """Validate and execute a move according to the session's mode (plus AI reply if enabled)."""
        with self.lock:
            ai_move_info: dict[str, Any] | None = None

            if self.mode == "classical":
                if cell_b is not None:
                    raise ValueError(
                        "Classical Tic-Tac-Toe accepts a single cell, not a two-cell quantum pair."
                    )
                target_cell = cell if cell is not None else cell_a
                if target_cell is None:
                    raise ValueError("Classical Tic-Tac-Toe requires 'cell' (0-8).")
                assert isinstance(self.engine, ClassicalTicTacToeEngine)
                state = self.engine.make_move(target_cell)

                if self.opponent == "ai" and not state["game_over"]:
                    ai_cell = self.engine.choose_ai_move(ai_player=self.engine.current_player)
                    ai_player = self.engine.current_player
                    state = self.engine.make_move(ai_cell)
                    ai_move_info = {
                        "player": ai_player,
                        "cell": ai_cell,
                        "explanation": {
                            "difficulty": self.difficulty,
                            "summary": f"Classical Minimax AI placed {ai_player} on Cell {ai_cell}.",
                        },
                    }
            else:
                if cell is not None and (cell_a is None or cell_b is None):
                    raise ValueError(
                        "Quantum Tic-Tac-Toe requires both 'cell_a' and 'cell_b' (0-8)."
                    )
                if cell_a is None or cell_b is None:
                    raise ValueError(
                        "Quantum Tic-Tac-Toe requires both 'cell_a' and 'cell_b' (0-8)."
                    )
                assert isinstance(self.engine, QuantumTicTacToeEngine)
                state = self.engine.make_move(cell_a, cell_b)

                if self.opponent == "ai" and not state["game_over"]:
                    empty_count = sum(1 for c in self.engine.board if c is None)
                    if empty_count >= 2:
                        ai_agent = QuantumAI(difficulty=self.difficulty, seed=self.ai_seed)
                        ai_decision = ai_agent.select_move(self.engine)
                        ai_a, ai_b = ai_decision["cell_a"], ai_decision["cell_b"]
                        state = self.engine.make_move(ai_a, ai_b)
                        ai_move_info = ai_decision

            self.last_ai_move = ai_move_info
            self.updated_at = _utc_now()
            self._sync_analytics()
            return self._attach_session_fields(state, ai_move=ai_move_info)

    def reset(self) -> dict[str, Any]:
        """Reset only this session's engine state."""
        with self.lock:
            self.engine.reset()
            self.match_uid = uuid4().hex
            self.last_ai_move = None
            self.updated_at = _utc_now()
            return self._attach_session_fields(self.engine.get_state(), ai_move=None)

    def get_circuit_metadata(self) -> dict[str, Any]:
        """Return this session's Qiskit QuantumCircuit diagram and metadata."""
        with self.lock:
            quantum_engine = self._require_quantum()
            metadata = quantum_engine.get_circuit_metadata()
            metadata["game_id"] = self.game_id
            return metadata

    def inspect_quantum_state(self, selected_qubits: str | list[int] | None = None) -> dict[str, Any]:
        """Inspect this session's actual Qiskit quantum state safely under session lock."""
        with self.lock:
            quantum_engine = self._require_quantum()
            return inspect_game_session_state(
                game_id=self.game_id,
                engine=quantum_engine,
                selected_qubits=selected_qubits,
            )

    def get_bloch_sphere_state(self, qubit_index: int = 0) -> dict[str, Any]:
        """Calculate single-qubit Bloch coordinates and purity under session lock."""
        with self.lock:
            quantum_engine = self._require_quantum()
            return get_qubit_bloch_state(
                game_id=self.game_id,
                engine=quantum_engine,
                qubit_index=qubit_index,
            )

    def run_bloch_gate_demo(
        self,
        qubit_index: int,
        gates: list[str],
        base_state: str = "session",
    ) -> dict[str, Any]:
        """Simulate a non-mutating single-qubit gate sequence on the Bloch sphere."""
        with self.lock:
            quantum_engine = self._require_quantum()
            return run_bloch_gate_demo(
                game_id=self.game_id,
                engine=quantum_engine,
                qubit_index=qubit_index,
                gates=gates,
                base_state=base_state,
            )

    def get_circuit_execution_timeline(self) -> dict[str, Any]:
        """Return Qiskit circuit and sequential operation history for this session."""
        with self.lock:
            quantum_engine = self._require_quantum()
            return get_circuit_execution_timeline(game_id=self.game_id, engine=quantum_engine)

    def inspect_circuit_step(
        self,
        step: int,
        selected_qubits: str | list[int] | None = None,
    ) -> dict[str, Any]:
        """Inspect before-and-after intermediate states at step `step` under session lock."""
        with self.lock:
            quantum_engine = self._require_quantum()
            return inspect_execution_step(
                game_id=self.game_id,
                engine=quantum_engine,
                step=step,
                selected_qubits=selected_qubits,
            )

    def run_measurement_experiment(
        self,
        qubits: list[int] | str | None = None,
        shots: int = 1000,
        basis: str = "Z",
    ) -> dict[str, Any]:
        """Run a non-mutating repeated-shot probability experiment under session lock."""
        with self.lock:
            quantum_engine = self._require_quantum()
            result = quantum_engine.run_measurement_experiment(
                qubits=qubits,
                shots=shots,
                basis=basis,
            )
            result["game_id"] = self.game_id
            return result

    def run_noise_experiment(
        self,
        channel: str,
        probability: float,
        qubits: list[int] | str | None = None,
        bloch_qubit: int | None = None,
        shots: int = 1000,
        seed: int | None = 42,
        source: str = "session",
    ) -> dict[str, Any]:
        """Run an isolated ideal vs noisy Qiskit simulation under session lock."""
        with self.lock:
            quantum_engine = self._require_quantum()
            return run_session_noise_experiment(
                game_id=self.game_id,
                engine=quantum_engine,
                channel=channel,
                probability=probability,
                qubits=qubits,
                bloch_qubit=bloch_qubit,
                shots=shots,
                seed=seed,
                source=source,
            )

    def get_replay(self) -> dict[str, Any]:
        """Return the immutable ordered replay timeline without altering the game session."""
        assert self.replay_service is not None
        return self.replay_service.get_replay(self.game_id)

    def replay_from_beginning(self, include_quantum_state: bool = True) -> dict[str, Any]:
        """Return the replay timeline starting at event index 0 without altering the session."""
        assert self.replay_service is not None
        return self.replay_service.replay_from_beginning(
            self.game_id,
            include_quantum_state=include_quantum_state,
        )

    def get_replay_event(
        self,
        event_index: int,
        include_quantum_state: bool = True,
        selected_qubits: str | list[int] | None = None,
    ) -> dict[str, Any]:
        """Retrieve a single immutable replay event and its historical state snapshot."""
        assert self.replay_service is not None
        return self.replay_service.get_event(
            self.game_id,
            event_index=event_index,
            include_quantum_state=include_quantum_state,
            selected_qubits=selected_qubits,
        )

    def summary(self) -> dict[str, Any]:
        """Return lightweight metadata for listing sessions."""
        with self.lock:
            return {
                "game_id": self.game_id,
                "mode": self.mode,
                "opponent": self.opponent,
                "difficulty": self.difficulty,
                "current_player": self.engine.current_player,
                "winner": self.engine.winner,
                "game_over": self.engine.winner is not None,
                "move_count": self.engine.move_count,
                "created_at": self.created_at,
                "updated_at": self.updated_at,
            }


class GameManager:
    """Thread-safe registry responsible for creating, retrieving, resetting, and deleting games."""

    def __init__(
        self,
        replay_service: ReplayService | None = None,
        analytics_service: AnalyticsService | None = None,
    ) -> None:
        self._sessions: dict[str, GameSession] = {}
        self.replay_service = replay_service or ReplayService()
        self.analytics_service = analytics_service
        self._lock = threading.RLock()

    def create_session(
        self,
        game_id: str | None = None,
        mode: GameMode = "quantum",
        opponent: OpponentType = "human",
        difficulty: AIDifficulty = "intermediate",
        ai_seed: int | None = 42,
        player_id: str = "default",
    ) -> GameSession:
        """Create and register a brand-new independent game session."""
        with self._lock:
            resolved_id = game_id or uuid4().hex[:12]
            if resolved_id in self._sessions:
                raise SessionAlreadyExistsError(f"Game session '{resolved_id}' already exists.")
            session = GameSession(
                game_id=resolved_id,
                mode=mode,
                opponent=opponent,
                difficulty=difficulty,
                ai_seed=ai_seed,
                player_id=player_id,
                replay_service=self.replay_service,
                analytics_service=self.analytics_service,
            )
            self._sessions[resolved_id] = session
            return session

    def get_session(self, game_id: str) -> GameSession:
        """Retrieve an existing session by ID or raise SessionNotFoundError."""
        with self._lock:
            session = self._sessions.get(game_id)
            if session is None:
                raise SessionNotFoundError(f"Game session '{game_id}' was not found.")
            return session

    def get_or_create_default_session(self) -> GameSession:
        """Return the legacy default quantum session, creating it lazily if absent."""
        with self._lock:
            session = self._sessions.get(DEFAULT_SESSION_ID)
            if session is None:
                session = GameSession(
                    game_id=DEFAULT_SESSION_ID,
                    mode="quantum",
                    opponent="human",
                    replay_service=self.replay_service,
                    analytics_service=self.analytics_service,
                )
                self._sessions[DEFAULT_SESSION_ID] = session
            return session

    def reset_session(self, game_id: str) -> GameSession:
        """Reset an existing session without affecting any other active sessions."""
        session = self.get_session(game_id)
        session.reset()
        return session

    def delete_session(self, game_id: str) -> None:
        """Remove a session by ID or raise SessionNotFoundError."""
        with self._lock:
            if game_id not in self._sessions:
                raise SessionNotFoundError(f"Game session '{game_id}' was not found.")
            del self._sessions[game_id]
            if self.replay_service.has_game(game_id):
                self.replay_service.clear_game(game_id)

    def list_sessions(self) -> list[dict[str, Any]]:
        """Return summaries of all active game sessions ordered by creation time."""
        with self._lock:
            sessions = sorted(self._sessions.values(), key=lambda s: s.created_at)
            return [session.summary() for session in sessions]

    def count_sessions(self) -> int:
        """Return total number of active game sessions."""
        with self._lock:
            return len(self._sessions)
