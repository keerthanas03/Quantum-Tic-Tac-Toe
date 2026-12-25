"""Immutable Game Replay and Quantum Timeline recording & playback service."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import threading
from types import MappingProxyType
from typing import Any, Literal

from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister

from circuit_executor import (
    MAX_FOCUSED_ACTIVE_QUBITS,
    _describe_operation,
    extract_operation_history,
)
from state_inspector import _get_qubit_labels, inspect_circuit_state

ReplayEventType = Literal[
    "player_turn",
    "move_selection",
    "gate_operation",
    "entanglement_change",
    "cycle_detected",
    "measurement",
    "collapse_result",
    "game_win",
    "game_draw",
]


class ReplayNotFoundError(KeyError):
    """Raised when no replay timeline exists for the requested game_id."""


class ReplayEventNotFoundError(IndexError):
    """Raised when a requested event index is outside the game's timeline."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _freeze_value(value: Any) -> Any:
    """Recursively convert mutable containers into immutable tuples and MappingProxyTypes."""
    if isinstance(value, MappingProxyType):
        return MappingProxyType({k: _freeze_value(v) for k, v in value.items()})
    if isinstance(value, dict):
        return MappingProxyType({k: _freeze_value(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_value(item) for item in value)
    return value


def _thaw_value(value: Any) -> Any:
    """Recursively convert frozen structures into fresh JSON-serializable dicts and lists."""
    if isinstance(value, (dict, MappingProxyType)):
        return {k: _thaw_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_thaw_value(item) for item in value]
    return value


@dataclass(frozen=True)
class CircuitInstructionRecord:
    """Immutable record of a single Qiskit gate or measurement instruction."""

    name: str
    qubits: tuple[int, ...]
    clbits: tuple[int, ...] = ()


@dataclass(frozen=True)
class ReplayStateSnapshot:
    """Immutable historical snapshot of board, entanglement graph, circuit, and collapse state."""

    mode: Literal["quantum", "classical"]
    classical_marks: tuple[str | None, ...]
    quantum_marks: tuple[tuple[MappingProxyType[str, Any], ...], ...]
    graph_nodes: tuple[MappingProxyType[str, Any], ...]
    graph_edges: tuple[MappingProxyType[str, Any], ...]
    current_player: str
    winner: str | None
    winning_line: tuple[int, ...] | None
    game_over: bool
    move_count: int
    circuit_diagram: str
    num_qubits: int
    num_clbits: int
    circuit_depth: int
    operations: tuple[MappingProxyType[str, Any], ...]
    circuit_instructions: tuple[CircuitInstructionRecord, ...]
    recorded_bitstring: str | None
    last_collapse: MappingProxyType[str, Any] | None
    measurement_results: tuple[MappingProxyType[str, Any], ...]
    highlighted_cells: tuple[int, ...] = ()
    cycle_nodes: tuple[int, ...] = ()
    component_nodes: tuple[int, ...] = ()
    active_operation_number: int | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a fresh mutable copy of this snapshot for serialization."""
        return {
            "mode": self.mode,
            "classical_marks": list(self.classical_marks),
            "quantum_marks": _thaw_value(self.quantum_marks),
            "graph": {
                "nodes": _thaw_value(self.graph_nodes),
                "edges": _thaw_value(self.graph_edges),
            },
            "current_player": self.current_player,
            "winner": self.winner,
            "winning_line": list(self.winning_line) if self.winning_line is not None else None,
            "game_over": self.game_over,
            "move_count": self.move_count,
            "circuit": {
                "circuit": self.circuit_diagram,
                "num_qubits": self.num_qubits,
                "num_clbits": self.num_clbits,
                "depth": self.circuit_depth,
                "operations": _thaw_value(self.operations),
                "active_operation_number": self.active_operation_number,
            },
            "recorded_bitstring": self.recorded_bitstring,
            "last_collapse": (
                _thaw_value(self.last_collapse) if self.last_collapse is not None else None
            ),
            "measurement_results": _thaw_value(self.measurement_results),
            "highlighted_cells": list(self.highlighted_cells),
            "cycle_nodes": list(self.cycle_nodes),
            "component_nodes": list(self.component_nodes),
        }


@dataclass(frozen=True)
class ReplayEvent:
    """Single immutable event in a game's chronological replay timeline."""

    event_index: int
    event_id: str
    game_id: str
    event_type: ReplayEventType
    move_id: int
    player: str | None
    title: str
    description: str
    explanation: str
    timestamp: datetime
    details: MappingProxyType[str, Any]
    snapshot: ReplayStateSnapshot

    def to_dict(self) -> dict[str, Any]:
        """Return a fresh JSON-serializable dictionary representation."""
        return {
            "event_index": self.event_index,
            "event_id": self.event_id,
            "game_id": self.game_id,
            "event_type": self.event_type,
            "move_id": self.move_id,
            "player": self.player,
            "title": self.title,
            "description": self.description,
            "explanation": self.explanation,
            "timestamp": self.timestamp.isoformat(),
            "details": _thaw_value(self.details),
            "snapshot": self.snapshot.to_dict(),
        }


@dataclass(frozen=True)
class ReplayGameMeta:
    """Immutable metadata for a recorded game's replay timeline."""

    game_id: str
    mode: Literal["quantum", "classical"]
    opponent: str
    difficulty: str
    created_at: datetime


def build_circuit_from_instructions(
    instructions: tuple[CircuitInstructionRecord, ...],
    num_cells: int = 9,
    max_moves: int = 9,
) -> QuantumCircuit:
    """Reconstruct an isolated historical Qiskit QuantumCircuit from stored instruction records."""
    q = QuantumRegister(num_cells, "q")
    m = QuantumRegister(max_moves, "m")
    c = ClassicalRegister(num_cells, "c")
    qc = QuantumCircuit(q, m, c)
    all_qubits = list(q) + list(m)
    all_clbits = list(c)

    for rec in instructions:
        qargs = [all_qubits[idx] for idx in rec.qubits]
        cargs = [all_clbits[idx] for idx in rec.clbits]
        if rec.name == "h":
            qc.h(qargs[0])
        elif rec.name == "x":
            qc.x(qargs[0])
        elif rec.name == "y":
            qc.y(qargs[0])
        elif rec.name == "z":
            qc.z(qargs[0])
        elif rec.name == "cx":
            qc.cx(qargs[0], qargs[1])
        elif rec.name == "measure":
            qc.measure(qargs[0], cargs[0])
        else:
            raise ValueError(f"Unsupported historical circuit instruction '{rec.name}'.")

    return qc


def capture_engine_snapshot(
    engine: Any,
    mode: Literal["quantum", "classical"] = "quantum",
    highlighted_cells: tuple[int, ...] = (),
    cycle_nodes: tuple[int, ...] = (),
    component_nodes: tuple[int, ...] = (),
    active_operation_number: int | None = None,
    recorded_bitstring_override: str | None = None,
) -> ReplayStateSnapshot:
    """Capture a complete, immutable state snapshot from a live engine at this instant."""
    if mode == "classical" or not hasattr(engine, "qc"):
        state = engine.get_state()
        return ReplayStateSnapshot(
            mode="classical",
            classical_marks=tuple(state["classical_marks"]),
            quantum_marks=tuple(() for _ in range(9)),
            graph_nodes=_freeze_value(state["graph"]["nodes"]),
            graph_edges=(),
            current_player=state["current_player"],
            winner=state["winner"],
            winning_line=(
                tuple(state["winning_line"]) if state["winning_line"] is not None else None
            ),
            game_over=bool(state["game_over"]),
            move_count=int(state["move_count"]),
            circuit_diagram="",
            num_qubits=0,
            num_clbits=0,
            circuit_depth=0,
            operations=(),
            circuit_instructions=(),
            recorded_bitstring=None,
            last_collapse=None,
            measurement_results=(),
            highlighted_cells=tuple(highlighted_cells),
            cycle_nodes=tuple(cycle_nodes),
            component_nodes=tuple(component_nodes),
            active_operation_number=None,
        )

    qc: QuantumCircuit = engine.qc
    instructions = tuple(
        CircuitInstructionRecord(
            name=inst.operation.name.lower(),
            qubits=tuple(qc.find_bit(q).index for q in inst.qubits),
            clbits=tuple(qc.find_bit(c).index for c in inst.clbits),
        )
        for inst in qc.data
        if inst.operation.name != "barrier"
    )
    operations = _freeze_value(extract_operation_history(qc))
    graph_data = engine.get_graph_data()
    latest_bitstring = (
        recorded_bitstring_override
        if recorded_bitstring_override is not None
        else (engine.measurement_results[-1]["bitstring"] if engine.measurement_results else None)
    )

    return ReplayStateSnapshot(
        mode="quantum",
        classical_marks=tuple(engine.board),
        quantum_marks=_freeze_value(engine.get_quantum_marks()),
        graph_nodes=_freeze_value(graph_data["nodes"]),
        graph_edges=_freeze_value(graph_data["edges"]),
        current_player=engine.current_player,
        winner=engine.winner,
        winning_line=tuple(engine.winning_line) if engine.winning_line is not None else None,
        game_over=engine.winner is not None,
        move_count=int(engine.move_count),
        circuit_diagram=str(qc.draw(output="text")),
        num_qubits=int(qc.num_qubits),
        num_clbits=int(qc.num_clbits),
        circuit_depth=int(qc.depth()),
        operations=operations,
        circuit_instructions=instructions,
        recorded_bitstring=latest_bitstring,
        last_collapse=(
            _freeze_value(engine.last_collapse) if engine.last_collapse is not None else None
        ),
        measurement_results=_freeze_value(engine.measurement_results),
        highlighted_cells=tuple(highlighted_cells),
        cycle_nodes=tuple(cycle_nodes),
        component_nodes=tuple(component_nodes),
        active_operation_number=active_operation_number,
    )


def _select_focus_qubits(
    qc: QuantumCircuit,
    snapshot: ReplayStateSnapshot,
    selected_qubits: str | list[int] | None,
) -> list[int] | str | None:
    """Choose a compact, informative qubit subset for historical quantum state inspection."""
    if selected_qubits is not None and (
        not isinstance(selected_qubits, str) or selected_qubits.strip()
    ):
        return selected_qubits

    touched: list[int] = sorted(
        {q for rec in snapshot.circuit_instructions for q in rec.qubits}
    )
    if not touched:
        return [0, 1] if qc.num_qubits >= 2 else None
    if len(touched) <= MAX_FOCUSED_ACTIVE_QUBITS:
        return touched

    # Prefer highlighted/cycle/component cell qubits, then remaining active cell qubits (up to 6).
    priority: list[int] = []
    for q_idx in (
        list(snapshot.cycle_nodes)
        + list(snapshot.component_nodes)
        + list(snapshot.highlighted_cells)
    ):
        if 0 <= q_idx < 9 and q_idx in touched and q_idx not in priority:
            priority.append(q_idx)

    for q_idx in touched:
        if q_idx < 9 and q_idx not in priority:
            priority.append(q_idx)

    for q_idx in touched:
        if q_idx not in priority:
            priority.append(q_idx)

    return sorted(priority[:MAX_FOCUSED_ACTIVE_QUBITS])


class ReplayService:
    """Thread-safe store of immutable game events and historical state snapshots by game_id."""

    def __init__(self) -> None:
        self._timelines: dict[str, list[ReplayEvent]] = {}
        self._meta: dict[str, ReplayGameMeta] = {}
        self._lock = threading.RLock()

    def initialize_game(
        self,
        game_id: str,
        engine: Any,
        mode: Literal["quantum", "classical"] = "quantum",
        opponent: str = "human",
        difficulty: str = "intermediate",
    ) -> ReplayEvent:
        """Start (or reset) an ordered immutable timeline for `game_id` with event #0."""
        with self._lock:
            self._meta[game_id] = ReplayGameMeta(
                game_id=game_id,
                mode=mode,
                opponent=opponent,
                difficulty=difficulty,
                created_at=_utc_now(),
            )
            self._timelines[game_id] = []

            if mode == "quantum":
                desc = (
                    "New Quantum Tic-Tac-Toe game initialized. All 9 cell qubits (q0–q8) "
                    "and 9 move ancillas (m0–m8) begin in |0⟩. Player X goes first."
                )
                expl = (
                    "Initial ground state |00...0⟩ with zero entanglement edges. "
                    "Player X will place the first superposition move across two cells."
                )
            else:
                desc = "New Classical Tic-Tac-Toe game initialized. Player X goes first."
                expl = "Deterministic 3×3 board starts empty with Player X on turn."

            snapshot = capture_engine_snapshot(engine, mode=mode)
            return self._append_event(
                game_id=game_id,
                event_type="player_turn",
                move_id=0,
                player="X",
                title="Game Started · Player X's Turn",
                description=desc,
                explanation=expl,
                details={"turn": "X", "initial": True, "mode": mode},
                snapshot=snapshot,
            )

    def _append_event(
        self,
        game_id: str,
        event_type: ReplayEventType,
        move_id: int,
        player: str | None,
        title: str,
        description: str,
        explanation: str,
        details: dict[str, Any],
        snapshot: ReplayStateSnapshot,
    ) -> ReplayEvent:
        with self._lock:
            if game_id not in self._timelines:
                self._meta[game_id] = ReplayGameMeta(
                    game_id=game_id,
                    mode=snapshot.mode,
                    opponent="human",
                    difficulty="intermediate",
                    created_at=_utc_now(),
                )
                self._timelines[game_id] = []

            timeline = self._timelines[game_id]
            event_index = len(timeline)
            event = ReplayEvent(
                event_index=event_index,
                event_id=f"{game_id}:evt:{event_index}",
                game_id=game_id,
                event_type=event_type,
                move_id=move_id,
                player=player,
                title=title,
                description=description,
                explanation=explanation,
                timestamp=_utc_now(),
                details=_freeze_value(details),
                snapshot=snapshot,
            )
            timeline.append(event)
            return event

    def record_event(
        self,
        game_id: str,
        event_type: ReplayEventType,
        move_id: int,
        player: str | None,
        title: str,
        description: str,
        explanation: str,
        details: dict[str, Any],
        snapshot: ReplayStateSnapshot,
    ) -> ReplayEvent:
        """Record an explicit immutable event with its pre-captured state snapshot."""
        return self._append_event(
            game_id=game_id,
            event_type=event_type,
            move_id=move_id,
            player=player,
            title=title,
            description=description,
            explanation=explanation,
            details=details,
            snapshot=snapshot,
        )

    def record_move_selection(
        self,
        game_id: str,
        engine: Any,
        player: str,
        move_id: int,
        cell_a: int | None = None,
        cell_b: int | None = None,
        cell: int | None = None,
        ancilla_idx: int | None = None,
        mode: Literal["quantum", "classical"] = "quantum",
    ) -> ReplayEvent:
        """Record the player's cell selection before gate/mark execution."""
        if mode == "classical":
            snapshot = capture_engine_snapshot(
                engine,
                mode="classical",
                highlighted_cells=(cell,) if cell is not None else (),
            )
            return self._append_event(
                game_id=game_id,
                event_type="move_selection",
                move_id=move_id,
                player=player,
                title=f"Move #{move_id}: Player {player} Selected Cell {cell}",
                description=f"Player {player} placed deterministic mark {player} on Cell {cell}.",
                explanation="Classical move locks one empty square without superposition or entanglement.",
                details={"cell": cell, "player": player, "move_id": move_id},
                snapshot=snapshot,
            )

        highlighted = tuple(c for c in (cell_a, cell_b) if c is not None)
        snapshot = capture_engine_snapshot(
            engine,
            mode="quantum",
            highlighted_cells=highlighted,
        )
        return self._append_event(
            game_id=game_id,
            event_type="move_selection",
            move_id=move_id,
            player=player,
            title=f"Move #{move_id}: Player {player} Selected Cells ({cell_a}, {cell_b})",
            description=(
                f"Player {player} chose Cell {cell_a} and Cell {cell_b} for quantum mark "
                f"{player}{move_id}, using move ancilla m{ancilla_idx}."
            ),
            explanation=(
                f"To place {player}{move_id} in a 50/50 superposition between Cell {cell_a} and "
                f"Cell {cell_b}, the circuit allocates ancilla m{ancilla_idx} and prepares a "
                "5-gate Hadamard + CNOT entangling sequence."
            ),
            details={
                "cell_a": cell_a,
                "cell_b": cell_b,
                "ancilla_idx": ancilla_idx,
                "ancilla_label": f"m{ancilla_idx}" if ancilla_idx is not None else None,
                "player": player,
                "move_id": move_id,
            },
            snapshot=snapshot,
        )

    def record_gate_operation(
        self,
        game_id: str,
        engine: Any,
        player: str,
        move_id: int,
        gate_name: str,
        qubit_indices: list[int],
    ) -> ReplayEvent:
        """Record a single Qiskit gate operation immediately after it is appended to qc."""
        qc: QuantumCircuit = engine.qc
        gate_upper = gate_name.upper()
        labels = _get_qubit_labels(qc, qubit_indices)
        control_qubit = qubit_indices[0] if gate_upper in ("CX", "CZ", "CY", "SWAP") and len(qubit_indices) >= 2 else None
        control_label = labels[0] if control_qubit is not None else None
        target_qubit = qubit_indices[1] if control_qubit is not None else qubit_indices[0]
        target_label = labels[1] if control_qubit is not None else labels[0]

        highlighted = tuple(q for q in qubit_indices if q < 9)
        snapshot = capture_engine_snapshot(
            engine,
            mode="quantum",
            highlighted_cells=highlighted,
        )
        op_num = len(snapshot.operations)
        snapshot = ReplayStateSnapshot(
            mode=snapshot.mode,
            classical_marks=snapshot.classical_marks,
            quantum_marks=snapshot.quantum_marks,
            graph_nodes=snapshot.graph_nodes,
            graph_edges=snapshot.graph_edges,
            current_player=snapshot.current_player,
            winner=snapshot.winner,
            winning_line=snapshot.winning_line,
            game_over=snapshot.game_over,
            move_count=snapshot.move_count,
            circuit_diagram=snapshot.circuit_diagram,
            num_qubits=snapshot.num_qubits,
            num_clbits=snapshot.num_clbits,
            circuit_depth=snapshot.circuit_depth,
            operations=snapshot.operations,
            circuit_instructions=snapshot.circuit_instructions,
            recorded_bitstring=snapshot.recorded_bitstring,
            last_collapse=snapshot.last_collapse,
            measurement_results=snapshot.measurement_results,
            highlighted_cells=snapshot.highlighted_cells,
            cycle_nodes=snapshot.cycle_nodes,
            component_nodes=snapshot.component_nodes,
            active_operation_number=op_num,
        )

        gate_sig = (
            f"{gate_upper}({control_label}, {target_label})"
            if control_label is not None
            else f"{gate_upper}({target_label})"
        )
        explanation = _describe_operation(gate_upper, target_label, control_label, None)

        return self._append_event(
            game_id=game_id,
            event_type="gate_operation",
            move_id=move_id,
            player=player,
            title=f"Move #{move_id} Gate #{op_num}: {gate_sig}",
            description=f"Applied unitary gate {gate_sig} (circuit depth {snapshot.circuit_depth}).",
            explanation=explanation,
            details={
                "operation_number": op_num,
                "gate_name": gate_upper,
                "target_qubit": target_qubit,
                "target_label": target_label,
                "control_qubit": control_qubit,
                "control_label": control_label,
                "affected_qubits": list(qubit_indices),
                "affected_qubit_labels": labels,
                "circuit_depth": snapshot.circuit_depth,
            },
            snapshot=snapshot,
        )

    def record_entanglement_change(
        self,
        game_id: str,
        engine: Any,
        player: str,
        move_id: int,
        cell_a: int,
        cell_b: int,
    ) -> ReplayEvent:
        """Record the updated entanglement graph and spooky marks after a quantum move."""
        snapshot = capture_engine_snapshot(
            engine,
            mode="quantum",
            highlighted_cells=(cell_a, cell_b),
        )
        edge_count = len(snapshot.graph_edges)
        return self._append_event(
            game_id=game_id,
            event_type="entanglement_change",
            move_id=move_id,
            player=player,
            title=f"Move #{move_id}: Entanglement Link ({cell_a} ↔ {cell_b}) Added",
            description=(
                f"Spooky mark {player}{move_id} now entangles Cell {cell_a} and Cell {cell_b} "
                f"({edge_count} active entanglement {'edge' if edge_count == 1 else 'edges'})."
            ),
            explanation=(
                f"Cells {cell_a} and {cell_b} share correlated quantum amplitudes controlled by "
                f"ancilla m{move_id - 1}. Measuring either cell determines the partner cell's assignment."
            ),
            details={
                "cell_a": cell_a,
                "cell_b": cell_b,
                "move_id": move_id,
                "player": player,
                "active_edges": edge_count,
            },
            snapshot=snapshot,
        )

    def record_cycle_detection(
        self,
        game_id: str,
        engine: Any,
        player: str,
        move_id: int,
        cycle_nodes: list[int],
        component_nodes: list[int],
    ) -> ReplayEvent:
        """Record detection of a closed entanglement loop prior to measurement."""
        snapshot = capture_engine_snapshot(
            engine,
            mode="quantum",
            highlighted_cells=tuple(component_nodes),
            cycle_nodes=tuple(cycle_nodes),
            component_nodes=tuple(component_nodes),
        )
        cycle_str = " – ".join(map(str, cycle_nodes))
        comp_str = ", ".join(map(str, component_nodes))
        return self._append_event(
            game_id=game_id,
            event_type="cycle_detected",
            move_id=move_id,
            player=player,
            title=f"Cycle Detected on Cells [{cycle_str}]!",
            description=(
                f"Move #{move_id} closed an entanglement loop across cells [{cycle_str}] "
                f"(connected component: [{comp_str}])."
            ),
            explanation=(
                "A closed cycle in the entanglement graph makes the spooky marks mutually dependent, "
                "forcing an immediate quantum measurement across all qubits in the connected component "
                f"[{comp_str}] to resolve the loop."
            ),
            details={
                "cycle_nodes": list(cycle_nodes),
                "component_nodes": list(component_nodes),
                "move_id": move_id,
                "player": player,
            },
            snapshot=snapshot,
        )

    def record_measurement(
        self,
        game_id: str,
        engine: Any,
        player: str,
        move_id: int,
        measured_qubits: list[int],
        bitstring: str,
        measured_bits: dict[int, int],
        cycle_nodes: list[int],
    ) -> ReplayEvent:
        """Record the non-unitary Qiskit StatevectorSampler(shots=1) measurement event."""
        snapshot = capture_engine_snapshot(
            engine,
            mode="quantum",
            highlighted_cells=tuple(measured_qubits),
            cycle_nodes=tuple(cycle_nodes),
            component_nodes=tuple(measured_qubits),
            recorded_bitstring_override=bitstring,
        )
        op_num = len(snapshot.operations)
        snapshot = ReplayStateSnapshot(
            mode=snapshot.mode,
            classical_marks=snapshot.classical_marks,
            quantum_marks=snapshot.quantum_marks,
            graph_nodes=snapshot.graph_nodes,
            graph_edges=snapshot.graph_edges,
            current_player=snapshot.current_player,
            winner=snapshot.winner,
            winning_line=snapshot.winning_line,
            game_over=snapshot.game_over,
            move_count=snapshot.move_count,
            circuit_diagram=snapshot.circuit_diagram,
            num_qubits=snapshot.num_qubits,
            num_clbits=snapshot.num_clbits,
            circuit_depth=snapshot.circuit_depth,
            operations=snapshot.operations,
            circuit_instructions=snapshot.circuit_instructions,
            recorded_bitstring=bitstring,
            last_collapse=snapshot.last_collapse,
            measurement_results=snapshot.measurement_results,
            highlighted_cells=snapshot.highlighted_cells,
            cycle_nodes=snapshot.cycle_nodes,
            component_nodes=snapshot.component_nodes,
            active_operation_number=op_num,
        )
        bit_summary = ", ".join(f"q{q}→{b}" for q, b in sorted(measured_bits.items()))
        return self._append_event(
            game_id=game_id,
            event_type="measurement",
            move_id=move_id,
            player=player,
            title=f"Quantum Measurement · |{bitstring}⟩",
            description=(
                f"Qiskit StatevectorSampler (shots=1) measured cell qubits {measured_qubits}, "
                f"sampling classical bitstring |{bitstring}⟩ ({bit_summary})."
            ),
            explanation=(
                "Non-unitary projective measurement collapses the entangled superposition onto one "
                f"definite computational basis outcome |{bitstring}⟩. In Qiskit big-endian order "
                f"(c8…c0), the sampled qubit outcomes are: {bit_summary}."
            ),
            details={
                "measured_qubits": list(measured_qubits),
                "bitstring": bitstring,
                "measured_bits": {int(k): int(v) for k, v in measured_bits.items()},
                "shots": 1,
                "sampler": "StatevectorSampler",
                "cycle_nodes": list(cycle_nodes),
            },
            snapshot=snapshot,
        )

    def record_collapse_result(
        self,
        game_id: str,
        engine: Any,
        player: str,
        move_id: int,
        collapse_result: dict[str, Any],
    ) -> ReplayEvent:
        """Record the classical cell assignments after measurement collapse resolves."""
        collapsed_cells = collapse_result["collapsed_cells"]
        cycle_nodes = collapse_result["cycle_nodes"]
        component_nodes = collapse_result["component_nodes"]
        bitstring = collapse_result["bitstring"]

        snapshot = capture_engine_snapshot(
            engine,
            mode="quantum",
            highlighted_cells=tuple(sorted(collapsed_cells.keys())),
            cycle_nodes=tuple(cycle_nodes),
            component_nodes=tuple(component_nodes),
            recorded_bitstring_override=bitstring,
        )
        collapsed_summary = ", ".join(
            f"Cell {cell} = {mark}" for cell, mark in sorted(collapsed_cells.items())
        )
        return self._append_event(
            game_id=game_id,
            event_type="collapse_result",
            move_id=move_id,
            player=player,
            title=f"Collapse Resolved · {collapsed_summary}",
            description=(
                f"Component [{', '.join(map(str, component_nodes))}] collapsed to classical marks: "
                f"{collapsed_summary}."
            ),
            explanation=(
                f"Using measured outcome |{bitstring}⟩ to orient the cycle [{', '.join(map(str, cycle_nodes))}], "
                "all forced connected moves cascaded deterministically, locking permanent classical "
                f"marks ({collapsed_summary}) and clearing the collapsed entanglement edges."
            ),
            details={
                "bitstring": bitstring,
                "cycle_nodes": list(cycle_nodes),
                "component_nodes": list(component_nodes),
                "measured_bits": {
                    int(k): int(v) for k, v in collapse_result["measured_bits"].items()
                },
                "collapsed_cells": {
                    int(k): v for k, v in collapsed_cells.items()
                },
            },
            snapshot=snapshot,
        )

    def record_game_outcome(
        self,
        game_id: str,
        engine: Any,
        move_id: int,
        winner: str,
        winning_line: list[int] | None = None,
        mode: Literal["quantum", "classical"] = "quantum",
    ) -> ReplayEvent:
        """Record winning or draw event."""
        snapshot = capture_engine_snapshot(
            engine,
            mode=mode,
            highlighted_cells=tuple(winning_line or ()),
        )
        if winner == "DRAW":
            return self._append_event(
                game_id=game_id,
                event_type="game_draw",
                move_id=move_id,
                player=None,
                title="Game Ended · Draw",
                description="Game concluded in a draw with no 3-in-a-row classical winner.",
                explanation=(
                    "Neither player holds a classical 3-in-a-row line (or both achieved one "
                    "simultaneously on collapse), and no legal two-cell quantum moves remain."
                ),
                details={"winner": "DRAW", "winning_line": None, "move_id": move_id},
                snapshot=snapshot,
            )

        line_str = ", ".join(map(str, winning_line or []))
        return self._append_event(
            game_id=game_id,
            event_type="game_win",
            move_id=move_id,
            player=winner,
            title=f"Player {winner} Wins!",
            description=f"Player {winner} completed a classical 3-in-a-row on cells ({line_str}).",
            explanation=(
                f"Victory is determined exclusively by collapsed classical marks. Player {winner} "
                f"owns all three cells ({line_str}) on the classical board."
            ),
            details={
                "winner": winner,
                "winning_line": list(winning_line) if winning_line is not None else None,
                "move_id": move_id,
            },
            snapshot=snapshot,
        )

    def record_player_turn(
        self,
        game_id: str,
        engine: Any,
        player: str,
        move_id: int,
        previous_player: str | None = None,
        mode: Literal["quantum", "classical"] = "quantum",
    ) -> ReplayEvent:
        """Record transition to the next player's turn."""
        snapshot = capture_engine_snapshot(engine, mode=mode)
        return self._append_event(
            game_id=game_id,
            event_type="player_turn",
            move_id=move_id,
            player=player,
            title=f"Player {player}'s Turn",
            description=(
                f"Turn passed from Player {previous_player} to Player {player} after Move #{move_id}."
                if previous_player
                else f"Player {player} is ready to move."
            ),
            explanation=f"Active turn indicator is now Player {player}.",
            details={
                "turn": player,
                "previous_player": previous_player,
                "move_id": move_id,
            },
            snapshot=snapshot,
        )

    def has_game(self, game_id: str) -> bool:
        """Return True if a replay timeline has been recorded for `game_id`."""
        with self._lock:
            return game_id in self._timelines

    def get_event_count(self, game_id: str) -> int:
        """Return number of recorded events for `game_id`."""
        with self._lock:
            if game_id not in self._timelines:
                raise ReplayNotFoundError(f"Replay timeline for game '{game_id}' was not found.")
            return len(self._timelines[game_id])

    def _build_move_milestones(self, timeline: list[ReplayEvent]) -> list[dict[str, Any]]:
        """Group ordered events into move-level milestones for quick scrubber navigation."""
        if not timeline:
            return []

        groups: dict[int, list[ReplayEvent]] = {}
        for event in timeline:
            groups.setdefault(event.move_id, []).append(event)

        milestones: list[dict[str, Any]] = []
        for move_id in sorted(groups.keys()):
            evts = groups[move_id]
            start_idx = evts[0].event_index
            end_idx = evts[-1].event_index

            # Pick the most informative representative event for the end-of-move state:
            # outcome -> collapse_result -> entanglement_change -> move_selection -> first event.
            preferred_order = (
                "game_win",
                "game_draw",
                "collapse_result",
                "entanglement_change",
                "move_selection",
                "player_turn",
            )
            rep_event = evts[-1]
            for kind in preferred_order:
                matches = [e for e in evts if e.event_type == kind]
                if matches:
                    rep_event = matches[-1]
                    break

            has_collapse = any(e.event_type == "collapse_result" for e in evts)
            has_outcome = any(e.event_type in ("game_win", "game_draw") for e in evts)

            if move_id == 0:
                label = "Start"
                summary = "Initial State (Move 0)"
                actor = evts[0].player
            else:
                sel = next((e for e in evts if e.event_type == "move_selection"), evts[0])
                actor = sel.player
                label = f"Move {move_id}"
                summary = sel.title

            milestones.append(
                {
                    "move_id": move_id,
                    "label": label,
                    "player": actor,
                    "summary": summary,
                    "event_index": rep_event.event_index,
                    "start_event_index": start_idx,
                    "end_event_index": end_idx,
                    "event_count": len(evts),
                    "has_collapse": has_collapse,
                    "has_outcome": has_outcome,
                }
            )
        return milestones

    def get_quantum_state_for_event(
        self,
        event: ReplayEvent,
        selected_qubits: str | list[int] | None = None,
    ) -> dict[str, Any] | None:
        """Compute historical Qiskit quantum state strictly from the event's frozen circuit snapshot."""
        if event.snapshot.mode != "quantum":
            return None

        historical_qc = build_circuit_from_instructions(event.snapshot.circuit_instructions)
        focus_qubits = _select_focus_qubits(historical_qc, event.snapshot, selected_qubits)
        return inspect_circuit_state(
            qc=historical_qc,
            selected_qubits=focus_qubits,
            recorded_bitstring=event.snapshot.recorded_bitstring,
        )

    def get_event(
        self,
        game_id: str,
        event_index: int,
        include_quantum_state: bool = True,
        selected_qubits: str | list[int] | None = None,
    ) -> dict[str, Any]:
        """Retrieve a single immutable event and its exact historical state snapshot."""
        with self._lock:
            timeline = self._timelines.get(game_id)
            if timeline is None:
                raise ReplayNotFoundError(f"Replay timeline for game '{game_id}' was not found.")
            if not (0 <= event_index < len(timeline)):
                raise ReplayEventNotFoundError(
                    f"Event index {event_index} out of range (0-{len(timeline) - 1})."
                )
            event = timeline[event_index]
            total_events = len(timeline)

        payload = event.to_dict()
        payload["total_events"] = total_events
        payload["quantum_state"] = (
            self.get_quantum_state_for_event(event, selected_qubits=selected_qubits)
            if include_quantum_state
            else None
        )
        return payload

    def get_replay(self, game_id: str) -> dict[str, Any]:
        """Return the full ordered immutable event sequence and move milestones for `game_id`."""
        with self._lock:
            timeline = self._timelines.get(game_id)
            if timeline is None:
                raise ReplayNotFoundError(f"Replay timeline for game '{game_id}' was not found.")
            meta = self._meta[game_id]
            events_copy = [event.to_dict() for event in timeline]
            milestones = self._build_move_milestones(timeline)
            last_snap = timeline[-1].snapshot

        return {
            "game_id": game_id,
            "mode": meta.mode,
            "opponent": meta.opponent,
            "difficulty": meta.difficulty,
            "is_immutable": True,
            "total_events": len(events_copy),
            "total_moves": last_snap.move_count,
            "winner": last_snap.winner,
            "winning_line": list(last_snap.winning_line) if last_snap.winning_line is not None else None,
            "game_over": last_snap.game_over,
            "move_milestones": milestones,
            "events": events_copy,
        }

    def replay_from_beginning(
        self,
        game_id: str,
        include_quantum_state: bool = True,
    ) -> dict[str, Any]:
        """Return the full replay timeline anchored at the initial event (event_index = 0)."""
        replay = self.get_replay(game_id)
        initial_event = self.get_event(
            game_id,
            0,
            include_quantum_state=include_quantum_state,
        )
        return {
            **replay,
            "current_event_index": 0,
            "current_event": initial_event,
        }

    def list_games(self) -> list[dict[str, Any]]:
        """List lightweight metadata for all recorded game replay timelines."""
        with self._lock:
            items: list[dict[str, Any]] = []
            for game_id, timeline in self._timelines.items():
                meta = self._meta[game_id]
                last_snap = timeline[-1].snapshot if timeline else None
                items.append(
                    {
                        "game_id": game_id,
                        "mode": meta.mode,
                        "opponent": meta.opponent,
                        "difficulty": meta.difficulty,
                        "total_events": len(timeline),
                        "move_count": last_snap.move_count if last_snap else 0,
                        "winner": last_snap.winner if last_snap else None,
                        "game_over": last_snap.game_over if last_snap else False,
                        "created_at": meta.created_at,
                    }
                )
            items.sort(key=lambda item: item["created_at"])
            return items

    def clear_game(self, game_id: str) -> None:
        """Delete the stored replay timeline for `game_id`."""
        with self._lock:
            if game_id not in self._timelines:
                raise ReplayNotFoundError(f"Replay timeline for game '{game_id}' was not found.")
            del self._timelines[game_id]
            del self._meta[game_id]
