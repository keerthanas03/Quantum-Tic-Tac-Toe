"""Single-qubit Bloch sphere extraction and gate demonstration via Qiskit."""

from __future__ import annotations

import math
from typing import Any

from qiskit import QuantumCircuit
from qiskit.quantum_info import DensityMatrix, Pauli, partial_trace

from state_inspector import (
    PURITY_TOLERANCE,
    _get_qubit_labels,
    _simulate_pure_or_projected_statevector,
    _simulate_unconditional_density_matrix,
)

SUPPORTED_DEMO_GATES: dict[str, dict[str, Any]] = {
    "H": {
        "name": "Hadamard (H)",
        "description": "180° rotation about the diagonal (X + Z)/√2 axis; maps |0⟩ ↔ |+⟩ and |1⟩ ↔ |−⟩.",
        "rotation_axis": {"x": 1.0 / math.sqrt(2.0), "y": 0.0, "z": 1.0 / math.sqrt(2.0)},
        "angle_radians": math.pi,
    },
    "X": {
        "name": "Pauli-X (Bit Flip)",
        "description": "180° rotation about the X axis; flips |0⟩ ↔ |1⟩ and leaves |+⟩, |−⟩ unchanged.",
        "rotation_axis": {"x": 1.0, "y": 0.0, "z": 0.0},
        "angle_radians": math.pi,
    },
    "Y": {
        "name": "Pauli-Y (Bit + Phase Flip)",
        "description": "180° rotation about the Y axis; flips |0⟩ ↔ |1⟩ with phase and preserves |+i⟩, |−i⟩.",
        "rotation_axis": {"x": 0.0, "y": 1.0, "z": 0.0},
        "angle_radians": math.pi,
    },
    "Z": {
        "name": "Pauli-Z (Phase Flip)",
        "description": "180° rotation about the Z axis; maps |+⟩ ↔ |−⟩ and leaves |0⟩, |1⟩ unchanged.",
        "rotation_axis": {"x": 0.0, "y": 0.0, "z": 1.0},
        "angle_radians": math.pi,
    },
}


def _clean_float(val: float, eps: float = 1e-12) -> float:
    return 0.0 if abs(val) < eps else float(val)


def _infer_state_label(
    x: float,
    y: float,
    z: float,
    length: float,
    is_pure: bool,
    tol: float = 1e-6,
) -> str | None:
    """Return canonical quantum state label when applicable."""
    if length <= 1e-6:
        return "Maximally Mixed (I/2)"

    if not is_pure:
        return "Partially Mixed State"

    basis_targets = (
        ("|0⟩", 0.0, 0.0, 1.0),
        ("|1⟩", 0.0, 0.0, -1.0),
        ("|+⟩", 1.0, 0.0, 0.0),
        ("|−⟩", -1.0, 0.0, 0.0),
        ("|+i⟩", 0.0, 1.0, 0.0),
        ("|−i⟩", 0.0, -1.0, 0.0),
    )
    for label, tx, ty, tz in basis_targets:
        if abs(x - tx) <= tol and abs(y - ty) <= tol and abs(z - tz) <= tol:
            return label

    return "Pure Superposition"


def extract_single_qubit_density_matrix(
    qc: QuantumCircuit,
    qubit_index: int,
    recorded_bitstring: str | None = None,
) -> DensityMatrix:
    """Trace out all other qubits to obtain the exact 1-qubit reduced DensityMatrix."""
    total_qubits = qc.num_qubits
    if not (0 <= qubit_index < total_qubits):
        raise ValueError(f"Qubit index {qubit_index} is out of range (0-{total_qubits - 1}).")

    has_measure = any(inst.operation.name == "measure" for inst in qc.data)
    if has_measure and recorded_bitstring is None:
        return _simulate_unconditional_density_matrix(qc, [qubit_index])

    full_sv = _simulate_pure_or_projected_statevector(
        qc,
        recorded_bitstring=recorded_bitstring,
    )
    traced_out = [idx for idx in range(total_qubits) if idx != qubit_index]
    return partial_trace(full_sv, traced_out)


def compute_bloch_from_density_matrix(dm: DensityMatrix) -> dict[str, Any]:
    """Compute exact Bloch coordinates, Pauli expectations, normalization, and purity."""
    if dm.num_qubits != 1:
        raise ValueError(f"Bloch sphere requires a single-qubit DensityMatrix, got {dm.num_qubits}.")

    x_exp = _clean_float(float(dm.expectation_value(Pauli("X")).real))
    y_exp = _clean_float(float(dm.expectation_value(Pauli("Y")).real))
    z_exp = _clean_float(float(dm.expectation_value(Pauli("Z")).real))

    bloch_length = _clean_float(math.sqrt(x_exp * x_exp + y_exp * y_exp + z_exp * z_exp))
    trace_val = _clean_float(float(dm.trace().real))
    purity_val = _clean_float(float(dm.purity().real))

    is_pure = abs(purity_val - 1.0) <= PURITY_TOLERANCE and abs(trace_val - 1.0) <= PURITY_TOLERANCE
    is_maximally_mixed = bloch_length <= 1e-9

    if bloch_length > 1e-9:
        norm_coords = {
            "x": _clean_float(x_exp / bloch_length),
            "y": _clean_float(y_exp / bloch_length),
            "z": _clean_float(z_exp / bloch_length),
        }
    else:
        norm_coords = {"x": 0.0, "y": 0.0, "z": 0.0}

    mat = dm.data
    label = _infer_state_label(x_exp, y_exp, z_exp, bloch_length, is_pure)

    return {
        "coordinates": {"x": x_exp, "y": y_exp, "z": z_exp},
        "normalized_coordinates": norm_coords,
        "expectation_values": {"x": x_exp, "y": y_exp, "z": z_exp},
        "bloch_length": bloch_length,
        "purity": purity_val,
        "trace": trace_val,
        "is_pure": is_pure,
        "is_mixed": not is_pure,
        "is_maximally_mixed": is_maximally_mixed,
        "state_label": label,
        "density_matrix": {
            "dimension": 2,
            "trace": trace_val,
            "purity": purity_val,
            "real_matrix": [[_clean_float(float(v.real)) for v in row] for row in mat],
            "imag_matrix": [[_clean_float(float(v.imag)) for v in row] for row in mat],
        },
    }


def _apply_gate_to_density_matrix(dm: DensityMatrix, gate_name: str) -> DensityMatrix:
    """Apply a single-qubit Clifford gate (H, X, Y, Z) to dm using Qiskit."""
    gate_upper = gate_name.strip().upper()
    if gate_upper not in SUPPORTED_DEMO_GATES:
        raise ValueError(
            f"Unsupported gate '{gate_name}'. Supported gates: {', '.join(SUPPORTED_DEMO_GATES)}."
        )
    gate_qc = QuantumCircuit(1)
    if gate_upper == "H":
        gate_qc.h(0)
    elif gate_upper == "X":
        gate_qc.x(0)
    elif gate_upper == "Y":
        gate_qc.y(0)
    elif gate_upper == "Z":
        gate_qc.z(0)
    return dm.evolve(gate_qc)


def get_qubit_bloch_state(
    game_id: str,
    engine: Any,
    qubit_index: int = 0,
) -> dict[str, Any]:
    """Extract Bloch vector and purity for one qubit of a single game session."""
    qc: QuantumCircuit = engine.qc
    latest_bitstring: str | None = (
        engine.measurement_results[-1]["bitstring"] if engine.measurement_results else None
    )
    dm = extract_single_qubit_density_matrix(
        qc=qc,
        qubit_index=qubit_index,
        recorded_bitstring=latest_bitstring,
    )
    bloch = compute_bloch_from_density_matrix(dm)
    label = _get_qubit_labels(qc, [qubit_index])[0]
    is_cell_qubit = qubit_index < engine.NUM_CELLS

    return {
        "game_id": game_id,
        "qubit_index": qubit_index,
        "qubit_label": label,
        "register_type": "cell" if is_cell_qubit else "ancilla_move",
        **bloch,
    }


def run_bloch_gate_demo(
    game_id: str,
    engine: Any,
    qubit_index: int,
    gates: list[str],
    base_state: str = "session",
) -> dict[str, Any]:
    """Demonstrate H/X/Y/Z gate action on a single qubit using Qiskit DensityMatrix evolution."""
    if not gates:
        raise ValueError("At least one gate (H, X, Y, or Z) must be provided.")

    if base_state not in ("session", "zero"):
        raise ValueError("base_state must be 'session' or 'zero'.")

    qc: QuantumCircuit = engine.qc
    if base_state == "zero":
        if not (0 <= qubit_index < qc.num_qubits):
            raise ValueError(f"Qubit index {qubit_index} is out of range (0-{qc.num_qubits - 1}).")
        start_dm = DensityMatrix.from_label("0")
    else:
        latest_bitstring: str | None = (
            engine.measurement_results[-1]["bitstring"] if engine.measurement_results else None
        )
        start_dm = extract_single_qubit_density_matrix(
            qc=qc,
            qubit_index=qubit_index,
            recorded_bitstring=latest_bitstring,
        )

    normalized_gates = [g.strip().upper() for g in gates]
    current_dm = start_dm
    previous_dm = start_dm
    for gate in normalized_gates:
        previous_dm = current_dm
        current_dm = _apply_gate_to_density_matrix(current_dm, gate)

    last_gate = normalized_gates[-1]
    gate_meta = SUPPORTED_DEMO_GATES[last_gate]
    label = _get_qubit_labels(qc, [qubit_index])[0]

    return {
        "game_id": game_id,
        "qubit_index": qubit_index,
        "qubit_label": label,
        "base_state": base_state,
        "gate_sequence": normalized_gates,
        "applied_gate": last_gate,
        "gate_name": gate_meta["name"],
        "gate_description": gate_meta["description"],
        "rotation_axis": gate_meta["rotation_axis"],
        "angle_radians": gate_meta["angle_radians"],
        "initial_state": compute_bloch_from_density_matrix(previous_dm),
        "final_state": compute_bloch_from_density_matrix(current_dm),
    }
