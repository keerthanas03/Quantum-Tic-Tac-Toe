"""Pydantic v2 request and response schemas for Quantum Tic-Tac-Toe API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class MoveRequest(BaseModel):
    """Payload for placing either a quantum 2-cell move or a classical 1-cell move."""

    cell: int | None = Field(
        default=None,
        ge=0,
        le=8,
        description="Single cell index (0-8) for Classical Tic-Tac-Toe.",
    )
    cell_a: int | None = Field(
        default=None,
        ge=0,
        le=8,
        description="First target cell index (0-8) for Quantum Tic-Tac-Toe.",
    )
    cell_b: int | None = Field(
        default=None,
        ge=0,
        le=8,
        description="Second target cell index (0-8) for Quantum Tic-Tac-Toe.",
    )


class CreateSessionRequest(BaseModel):
    """Optional payload when creating a new game session."""

    game_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9_-]+$",
        description="Optional custom alphanumeric/hyphen/underscore session ID.",
    )
    mode: Literal["quantum", "classical"] = Field(
        default="quantum",
        description="Game engine mode: 'quantum' or 'classical'.",
    )
    opponent: Literal["human", "ai"] = Field(
        default="human",
        description="Opponent type: local 'human' (2-player) or 'ai'.",
    )
    difficulty: Literal["beginner", "intermediate", "advanced"] = Field(
        default="intermediate",
        description="AI difficulty level when opponent is 'ai'.",
    )
    ai_seed: int | None = Field(
        default=42,
        ge=0,
        description="Optional random seed for reproducible AI evaluations.",
    )


class QuantumMarkSchema(BaseModel):
    """Single spooky/quantum mark residing in a cell."""

    move_id: int
    player: Literal["X", "O"]
    paired_cell: int


class GraphNodeSchema(BaseModel):
    """Entanglement graph node representing a board cell."""

    id: int
    classical_mark: Literal["X", "O"] | None


class GraphEdgeSchema(BaseModel):
    """Entanglement graph edge representing an active quantum move."""

    source: int
    target: int
    move_id: int
    player: Literal["X", "O"]


class GraphSchema(BaseModel):
    """Serialized NetworkX entanglement graph."""

    nodes: list[GraphNodeSchema]
    edges: list[GraphEdgeSchema]


class EventLogEntrySchema(BaseModel):
    """Plain-English event entry in the move/collapse history."""

    id: int
    type: Literal["info", "move", "collapse", "win", "draw"]
    message: str
    player: Literal["X", "O"] | None = None
    move_id: int | None = None
    bitstring: str | None = None


class CollapseResultSchema(BaseModel):
    """Measurement and collapse outcome returned when a cycle resolves."""

    bitstring: str
    board: list[Literal["X", "O"] | None]
    cycle_nodes: list[int]
    component_nodes: list[int]
    measured_bits: dict[int, int]
    collapsed_cells: dict[int, Literal["X", "O"]]


class GameStateResponse(BaseModel):
    """Complete serializable state of a Classical or Quantum Tic-Tac-Toe session."""

    game_id: str
    mode: Literal["quantum", "classical"] = "quantum"
    opponent: Literal["human", "ai"] = "human"
    difficulty: Literal["beginner", "intermediate", "advanced"] = "intermediate"
    classical_marks: list[Literal["X", "O"] | None]
    quantum_marks: list[list[QuantumMarkSchema]]
    graph: GraphSchema
    current_player: Literal["X", "O"]
    winner: Literal["X", "O", "DRAW"] | None
    winning_line: list[int] | None
    game_over: bool
    move_count: int
    last_event: str
    event_log: list[EventLogEntrySchema]
    last_collapse: CollapseResultSchema | None
    measurement_results: list[CollapseResultSchema]
    ai_move: dict[str, Any] | None = None


class SessionSummaryResponse(BaseModel):
    """Lightweight summary of an active game session."""

    game_id: str
    mode: Literal["quantum", "classical"]
    opponent: Literal["human", "ai"]
    difficulty: Literal["beginner", "intermediate", "advanced"]
    current_player: Literal["X", "O"]
    winner: Literal["X", "O", "DRAW"] | None
    game_over: bool
    move_count: int
    created_at: datetime
    updated_at: datetime


class SessionListResponse(BaseModel):
    """List of currently active game sessions."""

    count: int
    sessions: list[SessionSummaryResponse]


class DeleteSessionResponse(BaseModel):
    """Confirmation payload after deleting a game session."""

    game_id: str
    deleted: bool
    message: str


class CircuitResponse(BaseModel):
    """Qiskit QuantumCircuit text diagram and metadata for a session."""

    game_id: str
    circuit: str
    num_qubits: int
    num_clbits: int
    depth: int


class HealthResponse(BaseModel):
    """Service health and active session count."""

    status: Literal["ok"]
    environment: str
    active_sessions: int


class BasisStateSchema(BaseModel):
    """Single computational basis state amplitude and probability entry."""

    index: int
    binary: str
    ket: str
    amplitude_real: float | None = None
    amplitude_imag: float | None = None
    magnitude: float | None = None
    phase_radians: float | None = None
    probability: float


class DensityMatrixSchema(BaseModel):
    """Density-matrix representation for pure or mixed (non-pure) quantum states."""

    dimension: int
    trace: float
    purity: float
    real_matrix: list[list[float]] | None = None
    imag_matrix: list[list[float]] | None = None


class QubitMetadataSchema(BaseModel):
    """Metadata describing a single qubit in the session's quantum circuit."""

    index: int
    label: str
    register_type: Literal["cell", "ancilla_move"]
    cell_index: int | None = None
    move_number: int | None = None
    active_in_circuit: bool


class QuantumStateGameSummarySchema(BaseModel):
    """High-level game state context shown alongside quantum state inspection."""

    current_player: Literal["X", "O"]
    move_count: int
    winner: Literal["X", "O", "DRAW"] | None
    game_over: bool
    active_entanglement_edges: int
    classical_marks: list[Literal["X", "O"] | None]


class QuantumStateInspectionResponse(BaseModel):
    """Structured Qiskit quantum state inspection payload for a single session."""

    game_id: str
    total_qubits: int
    inspected_qubits: list[int]
    inspected_qubit_labels: list[str]
    total_basis_states: int
    non_zero_basis_states: int
    bit_order: str
    state_type: Literal["statevector", "density_matrix"]
    is_pure: bool
    purity: float
    norm: float
    trace: float
    is_normalized: bool
    basis_states: list[BasisStateSchema]
    density_matrix: DensityMatrixSchema | None = None
    qubit_metadata: list[QubitMetadataSchema]
    measurement_results: list[CollapseResultSchema]
    game_summary: QuantumStateGameSummarySchema


class BlochCoordinatesSchema(BaseModel):
    """3D Cartesian Bloch coordinates (x, y, z)."""

    x: float
    y: float
    z: float


class BlochPayloadSchema(BaseModel):
    """Single-qubit Bloch vector, expectation values, purity, and 2x2 density matrix."""

    coordinates: BlochCoordinatesSchema
    normalized_coordinates: BlochCoordinatesSchema
    expectation_values: BlochCoordinatesSchema
    bloch_length: float
    purity: float
    trace: float
    is_pure: bool
    is_mixed: bool
    is_maximally_mixed: bool
    state_label: str | None = None
    density_matrix: DensityMatrixSchema


class BlochStateResponse(BlochPayloadSchema):
    """Single-qubit Bloch sphere state for a session qubit."""

    game_id: str
    qubit_index: int
    qubit_label: str
    register_type: Literal["cell", "ancilla_move"]


class BlochGateDemoRequest(BaseModel):
    """Request payload for demonstrating single-qubit H/X/Y/Z gates on the Bloch sphere."""

    qubit: int = Field(default=0, ge=0, le=17, description="Target qubit index (0-17).")
    gates: list[Literal["H", "X", "Y", "Z"]] = Field(
        ...,
        min_length=1,
        max_length=16,
        description="Ordered sequence of single-qubit gates to apply in Qiskit.",
    )
    base_state: Literal["session", "zero"] = Field(
        default="session",
        description="Start from the session qubit's reduced density matrix or pure |0⟩.",
    )


class BlochGateDemoResponse(BaseModel):
    """Exact Qiskit gate demonstration response with rotation axis for faithful animation."""

    game_id: str
    qubit_index: int
    qubit_label: str
    base_state: Literal["session", "zero"]
    gate_sequence: list[Literal["H", "X", "Y", "Z"]]
    applied_gate: Literal["H", "X", "Y", "Z"]
    gate_name: str
    gate_description: str
    rotation_axis: BlochCoordinatesSchema
    angle_radians: float
    initial_state: BlochPayloadSchema
    final_state: BlochPayloadSchema


class CircuitOperationSchema(BaseModel):
    """Single Qiskit gate or measurement operation recorded in circuit order."""

    operation_number: int
    gate_name: str
    is_unitary: bool
    operation_category: Literal["unitary_gate", "non_unitary_measurement"]
    target_qubit: int
    target_label: str
    control_qubit: int | None = None
    control_label: str | None = None
    clbit: int | None = None
    clbit_label: str | None = None
    affected_qubits: list[int]
    affected_qubit_labels: list[str]
    circuit_depth: int
    description: str


class CircuitExecutionTimelineResponse(BaseModel):
    """Full Qiskit circuit diagram and sequential operation history for a session."""

    game_id: str
    total_operations: int
    num_qubits: int
    num_clbits: int
    total_depth: int
    circuit_diagram: str
    operations: list[CircuitOperationSchema]


class IntermediateQuantumStateSchema(BaseModel):
    """Intermediate Qiskit state representation at a given execution step."""

    total_qubits: int
    inspected_qubits: list[int]
    inspected_qubit_labels: list[str]
    total_basis_states: int
    non_zero_basis_states: int
    bit_order: str
    state_type: Literal["statevector", "density_matrix"]
    is_pure: bool
    purity: float
    norm: float
    trace: float
    is_normalized: bool
    basis_states: list[BasisStateSchema]
    density_matrix: DensityMatrixSchema | None = None


class CircuitStepInspectionResponse(BaseModel):
    """Before-and-after quantum state snapshot for a single circuit execution step."""

    game_id: str
    step: int
    total_operations: int
    focus_mode: Literal["active_subsystem", "initial_subsystem", "full_system", "custom_qubits"]
    current_operation: CircuitOperationSchema | None = None
    transition_note: str
    prefix_circuit_diagram: str
    before_state: IntermediateQuantumStateSchema | None = None
    after_state: IntermediateQuantumStateSchema


class MeasurementExperimentRequest(BaseModel):
    """Request payload for an independent repeated-shot probability simulation."""

    qubits: list[int] | None = Field(
        default=None,
        description="Optional list of 1-8 qubit indices (0-17) to measure; defaults to active cell qubits.",
    )
    shots: int = Field(
        default=1000,
        ge=1,
        le=100000,
        description="Number of independent measurement shots (1-100,000).",
    )
    basis: Literal["Z", "X", "Y"] = Field(
        default="Z",
        description="Measurement basis: Z (computational), X (Hadamard), or Y (circular).",
    )


class MeasurementOutcomeSchema(BaseModel):
    """Theoretical vs observed statistics for a single measurement outcome bitstring."""

    binary: str
    ket: str
    theoretical_probability: float
    observed_count: int
    observed_frequency: float
    abs_difference: float


class MeasurementExperimentResponse(BaseModel):
    """Structured results from an independent repeated-shot Qiskit probability simulation."""

    game_id: str
    experiment_type: Literal["independent_repeated_shots"]
    session_mutated: bool
    sampler_backend: str
    shots: int
    basis: Literal["Z", "X", "Y"]
    basis_description: str
    measured_qubits: list[int]
    measured_qubit_labels: list[str]
    bit_order: str
    theoretical_probabilities: dict[str, float]
    observed_counts: dict[str, int]
    observed_frequencies: dict[str, float]
    outcomes: list[MeasurementOutcomeSchema]
    total_variation_distance: float
    max_abs_error: float


class NoiseExperimentRequest(BaseModel):
    """Request payload for an isolated Qiskit noise and decoherence simulation."""

    channel: Literal[
        "bit_flip",
        "phase_flip",
        "depolarizing",
        "amplitude_damping",
        "phase_damping",
    ] = Field(..., description="Quantum noise channel to apply.")
    probability: float = Field(
        default=0.2,
        ge=0.0,
        le=1.0,
        description="Noise probability / damping parameter in [0.0, 1.0].",
    )
    qubits: list[int] | None = Field(
        default=None,
        description="Optional 1-8 qubit indices (0-17) for measurement distribution comparison.",
    )
    bloch_qubit: int | None = Field(
        default=None,
        ge=0,
        le=17,
        description="Optional single qubit index (0-17) for Ideal vs Noisy Bloch inspection.",
    )
    shots: int = Field(
        default=1000,
        ge=1,
        le=100000,
        description="Repeated measurement shots for ideal and noisy density matrices.",
    )
    seed: int | None = Field(
        default=42,
        ge=0,
        description="Optional non-negative random seed for reproducible sampling.",
    )
    source: Literal["session", "superposition", "bell"] = Field(
        default="session",
        description="Target circuit: active session circuit, |+⟩ probe, or Bell pair probe.",
    )


class NoiseDensitySummarySchema(BaseModel):
    """Density matrix summary with purity and optional matrix entries."""

    dimension: int
    trace: float
    purity: float
    is_pure: bool
    real_matrix: list[list[float]] | None = None
    imag_matrix: list[list[float]] | None = None


class NoiseBranchResultSchema(BaseModel):
    """Ideal or noisy simulation branch output."""

    density_matrix: NoiseDensitySummarySchema
    bloch: BlochPayloadSchema
    counts: dict[str, int]
    frequencies: dict[str, float]
    probabilities: dict[str, float]


class NoiseOutcomeComparisonSchema(BaseModel):
    """Comparison row between ideal and noisy outcome probabilities and counts."""

    binary: str
    ket: str
    ideal_probability: float
    noisy_probability: float
    probability_delta: float
    ideal_count: int
    noisy_count: int
    ideal_frequency: float
    noisy_frequency: float


class NoiseExperimentResponse(BaseModel):
    """Full Ideal vs Noisy Qiskit simulation report."""

    game_id: str
    source: Literal["session", "superposition", "bell"]
    session_mutated: bool
    channel: Literal[
        "bit_flip",
        "phase_flip",
        "depolarizing",
        "amplitude_damping",
        "phase_damping",
    ]
    channel_name: str
    parameter_name: str
    channel_description: str
    probability: float
    shots: int
    seed: int | None = None
    application_mode: Literal["gate_level_kraus", "reduced_state_kraus"]
    measured_qubits: list[int]
    measured_qubit_labels: list[str]
    bloch_qubit: int
    bloch_qubit_label: str
    state_fidelity: float
    purity_drop: float
    total_variation_distance: float
    ideal: NoiseBranchResultSchema
    noisy: NoiseBranchResultSchema
    outcomes: list[NoiseOutcomeComparisonSchema]


class CreateRoomRequest(BaseModel):
    """Payload for creating a private 2-player room."""

    mode: Literal["quantum", "classical"] = Field(
        default="quantum",
        description="Game mode for this private room.",
    )
    player_name: str | None = Field(
        default=None,
        max_length=32,
        description="Optional display name for Player X.",
    )


class JoinRoomRequest(BaseModel):
    """Payload for joining an existing private room as Player O."""

    player_name: str | None = Field(
        default=None,
        max_length=32,
        description="Optional display name for Player O.",
    )


class PlayerSlotSchema(BaseModel):
    """Public player presence info (secret token is never exposed)."""

    symbol: Literal["X", "O"]
    player_name: str
    connected: bool
    last_seen: datetime


class RoomInfoSchema(BaseModel):
    """Room status and player presence metadata."""

    room_code: str
    mode: Literal["quantum", "classical"]
    status: Literal["waiting_for_opponent", "active", "player_disconnected", "finished"]
    has_opponent: bool
    players: dict[str, PlayerSlotSchema]
    rematch_votes: list[Literal["X", "O"]]
    created_at: datetime


class RoomSnapshotResponse(BaseModel):
    """Synchronized room status and authoritative server game state."""

    room: RoomInfoSchema
    game_state: GameStateResponse


class RoomCredentialsResponse(RoomSnapshotResponse):
    """Returned only to the creating/joining player with their secret player_token."""

    room_code: str
    player_symbol: Literal["X", "O"]
    player_token: str


class ReplayCircuitSnapshotSchema(BaseModel):
    """Historical Qiskit circuit diagram, operations, and metadata at a timeline event."""

    circuit: str
    num_qubits: int
    num_clbits: int
    depth: int
    operations: list[CircuitOperationSchema]
    active_operation_number: int | None = None


class ReplaySnapshotSchema(BaseModel):
    """Immutable historical snapshot of board, entanglement graph, circuit, and collapses."""

    mode: Literal["quantum", "classical"]
    classical_marks: list[Literal["X", "O"] | None]
    quantum_marks: list[list[QuantumMarkSchema]]
    graph: GraphSchema
    current_player: Literal["X", "O"]
    winner: Literal["X", "O", "DRAW"] | None
    winning_line: list[int] | None
    game_over: bool
    move_count: int
    circuit: ReplayCircuitSnapshotSchema
    recorded_bitstring: str | None = None
    last_collapse: CollapseResultSchema | None = None
    measurement_results: list[CollapseResultSchema]
    highlighted_cells: list[int] = Field(default_factory=list)
    cycle_nodes: list[int] = Field(default_factory=list)
    component_nodes: list[int] = Field(default_factory=list)


class ReplayEventSchema(BaseModel):
    """Single immutable event recorded in chronological order for a game."""

    event_index: int
    event_id: str
    game_id: str
    event_type: Literal[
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
    move_id: int
    player: Literal["X", "O"] | None = None
    title: str
    description: str
    explanation: str
    timestamp: str
    details: dict[str, Any]
    snapshot: ReplaySnapshotSchema


class ReplayMoveMilestoneSchema(BaseModel):
    """Move-level milestone pointing into the ordered replay event timeline."""

    move_id: int
    label: str
    player: Literal["X", "O"] | None = None
    summary: str
    event_index: int
    start_event_index: int
    end_event_index: int
    event_count: int
    has_collapse: bool
    has_outcome: bool


class ReplayTimelineResponse(BaseModel):
    """Complete ordered immutable replay timeline for one game session."""

    game_id: str
    mode: Literal["quantum", "classical"]
    opponent: Literal["human", "ai"]
    difficulty: Literal["beginner", "intermediate", "advanced"]
    is_immutable: bool
    total_events: int
    total_moves: int
    winner: Literal["X", "O", "DRAW"] | None
    winning_line: list[int] | None
    game_over: bool
    move_milestones: list[ReplayMoveMilestoneSchema]
    events: list[ReplayEventSchema]


class ReplayEventDetailResponse(ReplayEventSchema):
    """Single replay event plus its historical Qiskit quantum state (non-mutating)."""

    total_events: int
    quantum_state: IntermediateQuantumStateSchema | None = None


class ReplayStartResponse(ReplayTimelineResponse):
    """Replay timeline initialized at event index 0 (replay from the beginning)."""

    current_event_index: int
    current_event: ReplayEventDetailResponse


class ReplayListItemSchema(BaseModel):
    """Lightweight summary of a recorded game timeline."""

    game_id: str
    mode: Literal["quantum", "classical"]
    opponent: Literal["human", "ai"]
    difficulty: Literal["beginner", "intermediate", "advanced"]
    total_events: int
    move_count: int
    winner: Literal["X", "O", "DRAW"] | None
    game_over: bool
    created_at: datetime


class ReplayListResponse(BaseModel):
    """List of recorded game replay timelines."""

    count: int
    replays: list[ReplayListItemSchema]


class ExperimentGateOpSchema(BaseModel):
    """Single validated gate operation inside an Experiment Studio circuit."""

    gate: str
    target: int
    control: int | None = None


class ExperimentNoiseConfigSchema(BaseModel):
    """Optional Kraus noise channel configuration for Experiment Studio."""

    enabled: bool = False
    channel: str = "depolarizing"
    probability: float = 0.1


class ExperimentConfigSchema(BaseModel):
    """Full validated configuration for a quantum experiment."""

    num_qubits: int = Field(default=2, ge=1, le=8)
    initial_states: list[str] | None = None
    gate_sequence: list[ExperimentGateOpSchema] = Field(default_factory=list)
    measurement_basis: str = "Z"
    shots: int = Field(default=1000, ge=1, le=100000)
    seed: int | None = Field(default=42, ge=0)
    measured_qubits: list[int] | None = None
    noise: ExperimentNoiseConfigSchema | None = None


class CreateExperimentRequest(BaseModel):
    """Payload for saving a new isolated quantum experiment."""

    experiment_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9_-]+$",
    )
    name: str = Field(..., min_length=1, max_length=80)
    description: str = Field(default="", max_length=400)
    config: ExperimentConfigSchema
    execute: bool = True


class UpdateExperimentRequest(BaseModel):
    """Payload for updating a saved experiment's name, description, or circuit."""

    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=400)
    config: ExperimentConfigSchema | None = None
    execute: bool = False


class CompareExperimentsRequest(BaseModel):
    """Payload requesting side-by-side comparison of 2+ saved experiments."""

    experiment_ids: list[str] = Field(..., min_length=2, max_length=8)


class ExperimentPreviewOperationSchema(BaseModel):
    """Structured gate operation entry for circuit preview rendering."""

    step: int
    gate: str
    arity: int
    target: int
    target_label: str
    control: int | None = None
    control_label: str | None = None
    description: str


class ExperimentPreviewResponse(BaseModel):
    """Validated non-mutating Qiskit circuit preview."""

    valid: bool
    num_qubits: int
    initial_states: list[str]
    gate_count: int
    user_depth: int
    total_depth: int
    circuit_diagram: str
    operations: list[ExperimentPreviewOperationSchema]


class ExperimentFinalStateSchema(BaseModel):
    """Final quantum state inspection payload for Experiment Studio."""

    num_qubits: int
    total_basis_states: int
    non_zero_basis_states: int
    bit_order: str
    state_type: Literal["statevector", "density_matrix"]
    is_pure: bool
    purity: float
    norm: float
    trace: float
    is_normalized: bool
    basis_states: list[BasisStateSchema]
    density_matrix: DensityMatrixSchema | None = None


class ExperimentBlochQubitSchema(BlochPayloadSchema):
    """Per-qubit reduced Bloch state inside an Experiment Studio run."""

    qubit_index: int
    qubit_label: str


class ExperimentMeasurementSchema(BaseModel):
    """Measurement probabilities and repeated-shot sampling summary."""

    sampler_backend: str
    shots: int
    basis: Literal["Z", "X", "Y"]
    basis_description: str
    measured_qubits: list[int]
    measured_qubit_labels: list[str]
    theoretical_probabilities: dict[str, float]
    observed_counts: dict[str, int]
    observed_frequencies: dict[str, float]
    outcomes: list[MeasurementOutcomeSchema]
    total_variation_distance: float
    max_abs_error: float


class ExperimentNoiseSummarySchema(BaseModel):
    """Noise fidelity and purity comparison when a Kraus channel is active."""

    channel: str
    channel_name: str
    probability: float
    state_fidelity: float
    ideal_purity: float
    noisy_purity: float
    purity_drop: float


class ExperimentExecutionResponse(BaseModel):
    """Full execution report for an isolated quantum experiment."""

    isolated_from_games: bool
    executed_at: datetime
    config: dict[str, Any]
    circuit: ExperimentPreviewResponse
    final_state: ExperimentFinalStateSchema
    qubit_bloch_states: list[ExperimentBlochQubitSchema]
    measurement: ExperimentMeasurementSchema
    noise_summary: ExperimentNoiseSummarySchema | None = None


class ExperimentRunHistoryItemSchema(BaseModel):
    """Lightweight record of one execution run on a saved experiment."""

    run_number: int
    executed_at: datetime
    depth: int
    gate_count: int
    purity: float
    is_pure: bool
    measurement_basis: Literal["Z", "X", "Y"]
    shots: int
    noise_enabled: bool
    top_outcome: str | None = None


class ExperimentSummarySchema(BaseModel):
    """Saved experiment summary shown in Experiment History."""

    experiment_id: str
    name: str
    description: str
    num_qubits: int
    gate_count: int
    measurement_basis: Literal["Z", "X", "Y"]
    shots: int
    noise_enabled: bool
    noise_channel: str | None = None
    has_executed: bool
    purity: float | None = None
    is_pure: bool | None = None
    run_count: int
    created_at: datetime
    updated_at: datetime


class ExperimentListResponse(BaseModel):
    """List of saved Quantum Experiment Studio experiments."""

    count: int
    experiments: list[ExperimentSummarySchema]


class ExperimentDetailResponse(BaseModel):
    """Full reopenable saved experiment record."""

    experiment_id: str
    name: str
    description: str
    isolated_from_games: bool
    config: dict[str, Any]
    latest_result: ExperimentExecutionResponse | None = None
    run_history: list[ExperimentRunHistoryItemSchema]
    created_at: datetime
    updated_at: datetime


class ExperimentCompareItemSchema(BaseModel):
    """Summary metrics and outcome probabilities for one compared experiment."""

    experiment_id: str
    name: str
    num_qubits: int
    initial_states: list[str]
    gate_count: int
    depth: int
    measurement_basis: Literal["Z", "X", "Y"]
    shots: int
    noise_enabled: bool
    noise_channel: str | None = None
    noise_probability: float | None = None
    is_pure: bool
    purity: float
    theoretical_probabilities: dict[str, float]
    observed_frequencies: dict[str, float]


class ExperimentPairwiseComparisonSchema(BaseModel):
    """Pairwise state fidelity and distribution distance between two experiments."""

    experiment_a_id: str
    experiment_a_name: str
    experiment_b_id: str
    experiment_b_name: str
    same_qubit_count: bool
    state_fidelity: float | None = None
    total_variation_distance: float
    purity_difference: float


class ExperimentCompareResponse(BaseModel):
    """Side-by-side comparison payload across 2+ experiments."""

    count: int
    outcome_keys: list[str]
    experiments: list[ExperimentCompareItemSchema]
    pairwise: list[ExperimentPairwiseComparisonSchema]


class DeleteExperimentResponse(BaseModel):
    """Confirmation payload after deleting a saved experiment."""

    experiment_id: str
    deleted: bool
    message: str


class LearningProgressSchema(BaseModel):
    """Learner progress, completed lessons, and quiz score summary."""

    total_lessons: int
    completed_count: int
    completion_percentage: float
    completed_lessons: list[str]
    explored_experiments: dict[str, list[str]]
    quiz_score: int
    quiz_attempted: int
    total_questions: int
    quiz_results: dict[str, Any]


class LearningModuleSummarySchema(BaseModel):
    """Summary metadata for one module in the 10-lesson curriculum."""

    lesson_id: str
    order: int
    title: str
    subtitle: str
    completed: bool
    experiment_explored: bool
    explored_options: list[str]
    quiz_answered: bool
    quiz_correct: bool


class LearningModuleListResponse(BaseModel):
    """Curriculum list and learner progress."""

    progress: LearningProgressSchema
    modules: list[LearningModuleSummarySchema]


class LearningRunRequest(BaseModel):
    """Optional parameters when running a lesson's interactive Qiskit experiment."""

    option_id: str | None = None
    shots: int | None = Field(default=None, ge=1, le=100000)
    noise_probability: float | None = Field(default=None, ge=0.0, le=1.0)


class LearningQuizRequest(BaseModel):
    """Submitted multiple-choice answer index for a lesson's knowledge check."""

    selected_index: int = Field(..., ge=0, le=10)


class LearningExperimentOutputSchema(BaseModel):
    """Result from executing a lesson experiment through the Qiskit simulation engine."""

    option_id: str
    label: str
    takeaway: str
    simulation: ExperimentExecutionResponse


class LearningModuleDetailResponse(BaseModel):
    """Full interactive lesson content plus live Qiskit demonstration output."""

    lesson: dict[str, Any]
    initial_experiment: LearningExperimentOutputSchema
    progress: LearningProgressSchema


class LearningRunResponse(LearningExperimentOutputSchema):
    """Response after running a lesson's interactive experiment."""

    lesson_id: str
    progress: LearningProgressSchema


class LearningQuizResponse(BaseModel):
    """Quiz grading response with explanation and updated progress/score."""

    lesson_id: str
    selected_index: int
    correct: bool
    correct_index: int
    explanation: str
    completed: bool
    progress: LearningProgressSchema



class AnalyticsMetricsSchema(BaseModel):
    """Real persisted game and experiment statistics for one isolated player."""

    total_games_played: int
    classical_games: int
    quantum_games: int
    wins: int
    losses: int
    draws: int
    ai_matches: int
    multiplayer_matches: int
    total_quantum_moves: int
    entanglement_events: int
    measurement_events: int
    collapse_events: int
    experiment_count: int
    incomplete_games_excluded: int


class AnalyticsRecentGameSchema(BaseModel):
    """Summary of one completed game record included in analytics."""

    match_uid: str
    game_id: str
    mode: str
    opponent: str
    is_multiplayer: bool
    player_symbol: str
    winner: str | None = None
    outcome: str | None = None
    quantum_moves: int
    classical_moves: int
    entanglement_events: int
    measurement_events: int
    collapse_events: int
    completed_at: str | None = None


class AnalyticsDashboardResponse(BaseModel):
    """Persistent Analytics Dashboard payload with date filtering and empty state."""

    player_id: str
    start_date: str | None = None
    end_date: str | None = None
    has_data: bool
    empty_state_message: str | None = None
    metrics: AnalyticsMetricsSchema
    recent_games: list[AnalyticsRecentGameSchema]


class ReportExperimentSummarySchema(BaseModel):
    """Stored experiment eligible for report generation and CSV/PDF export."""

    experiment_id: str
    player_id: str
    name: str
    description: str
    num_qubits: int
    gate_count: int
    measurement_basis: str
    shots: int
    noise_enabled: bool
    noise_channel: str | None = None
    has_executed: bool
    purity: float | None = None
    created_at: str
    updated_at: str


class ReportExperimentListResponse(BaseModel):
    """List of saved experiments eligible for reports."""

    player_id: str
    count: int
    experiments: list[ReportExperimentSummarySchema]


class ExperimentReportInitialStateItem(BaseModel):
    """Initial quantum state descriptor for a single qubit."""

    qubit: str
    state_id: str
    label: str
    description: str


class ExperimentReportResponse(BaseModel):
    """Comprehensive Quantum Experiment Report generated from real stored Qiskit data."""

    report_id: str
    generated_at: str
    experiment_id: str
    player_id: str
    name: str
    description: str
    experiment_configuration: dict[str, Any]
    initial_quantum_state: list[ExperimentReportInitialStateItem]
    circuit_operations: dict[str, Any]
    measurement_settings: dict[str, Any]
    noise_configuration: dict[str, Any]
    theoretical_probabilities: dict[str, float]
    observed_measurement_results: dict[str, Any]
    final_state: dict[str, Any]
    qubit_bloch_states: list[dict[str, Any]]
    conclusions: list[str]
