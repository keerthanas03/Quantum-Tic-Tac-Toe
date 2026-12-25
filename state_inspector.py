"""Exact Qiskit quantum state extraction and analysis for Quantum Tic-Tac-Toe."""

from __future__ import annotations

import cmath
from typing import Any

import numpy as np
from qiskit import QuantumCircuit
from qiskit.quantum_info import DensityMatrix, Statevector, partial_trace

MAX_REDUCED_SUBSET_QUBITS = 8
MAX_DENSE_MATRIX_QUBITS = 4
DEFAULT_ZERO_THRESHOLD = 1e-12
PURITY_TOLERANCE = 1e-6


def parse_qubit_selection(raw_qubits: str | list[int] | None, total_qubits: int) -> list[int] | None:
    """Parse and validate requested qubit indices for state inspection."""
    if raw_qubits is None:
        return None

    if isinstance(raw_qubits, str):
        stripped = raw_qubits.strip()
        if not stripped:
            return None
        try:
            parsed = [int(part.strip()) for part in stripped.split(",") if part.strip()]
        except ValueError as exc:
            raise ValueError("Qubit selection must be comma-separated integers.") from exc
    else:
        parsed = list(raw_qubits)

    if not parsed:
        return None

    unique_sorted = sorted(set(parsed))
    for q_idx in unique_sorted:
        if not (0 <= q_idx < total_qubits):
            raise ValueError(f"Qubit index {q_idx} is out of range (0-{total_qubits - 1}).")

    if len(unique_sorted) != total_qubits and len(unique_sorted) > MAX_REDUCED_SUBSET_QUBITS:
        raise ValueError(
            f"Reduced subsystem inspection supports 1 to {MAX_REDUCED_SUBSET_QUBITS} qubits "
            f"(or all {total_qubits} qubits)."
        )

    return unique_sorted


def _get_qubit_labels(qc: QuantumCircuit, indices: list[int]) -> list[str]:
    """Return human-readable register labels (e.g., q0, m0) for qubit indices."""
    labels: list[str] = []
    for idx in indices:
        bit = qc.qubits[idx]
        loc = qc.find_bit(bit)
        if loc.registers:
            reg, reg_idx = loc.registers[0]
            labels.append(f"{reg.name}{reg_idx}")
        else:
            labels.append(f"q{idx}")
    return labels


def _project_statevector_bit(sv: Statevector, qubit_idx: int, bit_value: int) -> Statevector:
    """Apply projective measurement |bit_value><bit_value| on qubit_idx and renormalize."""
    data = sv.data.copy()
    indices = np.arange(len(data))
    keep_mask = ((indices >> qubit_idx) & 1) == bit_value
    data[~keep_mask] = 0.0
    norm = float(np.linalg.norm(data))
    if norm <= DEFAULT_ZERO_THRESHOLD:
        raise ValueError(
            f"Measured bit {bit_value} on qubit {qubit_idx} has zero probability in the current state."
        )
    return Statevector(data / norm)


def _dephase_density_matrix(dm: DensityMatrix, local_qubit_idx: int) -> DensityMatrix:
    """Apply unconditional projective measurement channel rho -> P0 rho P0 + P1 rho P1."""
    mat = dm.data
    dim = mat.shape[0]
    indices = np.arange(dim)
    bit_vals = (indices >> local_qubit_idx) & 1
    same_bit = bit_vals[:, None] == bit_vals[None, :]
    dephased = np.where(same_bit, mat, 0.0 + 0.0j)
    return DensityMatrix(dephased)


def _simulate_pure_or_projected_statevector(
    qc: QuantumCircuit,
    recorded_bitstring: str | None = None,
) -> Statevector:
    """Evolve qc into an exact Qiskit Statevector, projecting mid-circuit measurements if provided."""
    has_measure = any(inst.operation.name == "measure" for inst in qc.data)
    if not has_measure:
        return Statevector.from_instruction(qc)

    if recorded_bitstring is None:
        raise ValueError(
            "Circuit contains measurement operations without a recorded outcome bitstring."
        )

    num_qubits = qc.num_qubits
    num_clbits = qc.num_clbits
    if len(recorded_bitstring) != num_clbits:
        raise ValueError(
            f"Recorded bitstring length ({len(recorded_bitstring)}) does not match "
            f"circuit classical bits ({num_clbits})."
        )

    sv = Statevector.from_label("0" * num_qubits)
    batch = QuantumCircuit(num_qubits)

    for inst in qc.data:
        name = inst.operation.name
        if name == "barrier":
            continue
        if name == "measure":
            if len(batch.data) > 0:
                sv = sv.evolve(batch)
                batch = QuantumCircuit(num_qubits)
            q_idx = qc.find_bit(inst.qubits[0]).index
            c_idx = qc.find_bit(inst.clbits[0]).index
            bit_val = int(recorded_bitstring[num_clbits - 1 - c_idx])
            sv = _project_statevector_bit(sv, q_idx, bit_val)
        else:
            qargs = [qc.find_bit(q).index for q in inst.qubits]
            batch.append(inst.operation, qargs)

    if len(batch.data) > 0:
        sv = sv.evolve(batch)

    return sv


def _simulate_unconditional_density_matrix(
    qc: QuantumCircuit,
    target_qubits: list[int],
) -> DensityMatrix:
    """Simulate a circuit containing measurements without conditioning on a shot outcome."""
    touched: set[int] = set(target_qubits)
    for inst in qc.data:
        if inst.operation.name == "barrier":
            continue
        for q in inst.qubits:
            touched.add(qc.find_bit(q).index)

    active_qubits = sorted(touched)
    if len(active_qubits) > MAX_REDUCED_SUBSET_QUBITS:
        raise ValueError(
            "Unconditional post-measurement density matrix requires <= "
            f"{MAX_REDUCED_SUBSET_QUBITS} active qubits when no shot bitstring is provided."
        )

    local_map = {global_idx: local_idx for local_idx, global_idx in enumerate(active_qubits)}
    num_active = len(active_qubits)
    dm = DensityMatrix.from_label("0" * num_active)
    batch = QuantumCircuit(num_active)

    for inst in qc.data:
        name = inst.operation.name
        if name == "barrier":
            continue
        if name == "measure":
            if len(batch.data) > 0:
                dm = dm.evolve(batch)
                batch = QuantumCircuit(num_active)
            q_idx = qc.find_bit(inst.qubits[0]).index
            dm = _dephase_density_matrix(dm, local_map[q_idx])
        else:
            qargs = [local_map[qc.find_bit(q).index] for q in inst.qubits]
            batch.append(inst.operation, qargs)

    if len(batch.data) > 0:
        dm = dm.evolve(batch)

    traced_out_local = [
        local_map[g_idx] for g_idx in active_qubits if g_idx not in target_qubits
    ]
    if traced_out_local:
        dm = partial_trace(dm, traced_out_local)
    return dm


def _serialize_statevector_basis(
    sv: Statevector,
    num_qubits: int,
    include_zero_states: bool,
) -> tuple[list[dict[str, Any]], float, float]:
    """Serialize a pure Qiskit Statevector into structured basis state records."""
    data = sv.data
    norm = float(np.linalg.norm(data))
    probs = np.abs(data) ** 2
    purity = float(np.sum(probs) ** 2 if len(data) == 1 else 1.0)
    # Exact purity of a normalized pure statevector is ||psi||^4 = (sum |a_i|^2)^2.
    total_prob = float(np.sum(probs))
    purity = total_prob * total_prob

    if include_zero_states:
        indices = range(len(data))
    else:
        indices = np.where(probs > DEFAULT_ZERO_THRESHOLD)[0].tolist()

    basis_states: list[dict[str, Any]] = []
    for idx in indices:
        amp = complex(data[idx])
        prob = float(probs[idx])
        mag = float(abs(amp))
        binary = format(idx, f"0{num_qubits}b")
        basis_states.append(
            {
                "index": int(idx),
                "binary": binary,
                "ket": f"|{binary}⟩",
                "amplitude_real": float(amp.real),
                "amplitude_imag": float(amp.imag),
                "magnitude": mag,
                "phase_radians": float(cmath.phase(amp)) if mag > DEFAULT_ZERO_THRESHOLD else None,
                "probability": prob,
            }
        )

    return basis_states, norm, purity


def _serialize_density_matrix(
    dm: DensityMatrix,
    num_qubits: int,
    include_zero_states: bool,
) -> dict[str, Any]:
    """Serialize a Qiskit DensityMatrix (pure or mixed) into structured JSON."""
    mat = dm.data
    trace_val = float(dm.trace().real)
    purity_val = float(dm.purity().real)
    is_pure = abs(purity_val - 1.0) <= PURITY_TOLERANCE and abs(trace_val - 1.0) <= PURITY_TOLERANCE

    if is_pure:
        pure_sv = dm.to_statevector()
        basis_states, sv_norm, _ = _serialize_statevector_basis(
            pure_sv,
            num_qubits=num_qubits,
            include_zero_states=include_zero_states,
        )
        density_payload = None
        if num_qubits <= MAX_DENSE_MATRIX_QUBITS:
            density_payload = {
                "dimension": int(mat.shape[0]),
                "trace": trace_val,
                "purity": purity_val,
                "real_matrix": [[float(v.real) for v in row] for row in mat],
                "imag_matrix": [[float(v.imag) for v in row] for row in mat],
            }
        return {
            "state_type": "statevector",
            "is_pure": True,
            "purity": purity_val,
            "norm": sv_norm,
            "trace": trace_val,
            "is_normalized": abs(sv_norm - 1.0) <= 1e-9,
            "basis_states": basis_states,
            "density_matrix": density_payload,
        }

    diag_probs = np.real(np.diag(mat))
    if include_zero_states:
        indices = range(mat.shape[0])
    else:
        indices = np.where(diag_probs > DEFAULT_ZERO_THRESHOLD)[0].tolist()

    basis_states = []
    for idx in indices:
        binary = format(idx, f"0{num_qubits}b")
        basis_states.append(
            {
                "index": int(idx),
                "binary": binary,
                "ket": f"|{binary}⟩",
                "amplitude_real": None,
                "amplitude_imag": None,
                "magnitude": None,
                "phase_radians": None,
                "probability": float(diag_probs[idx]),
            }
        )

    density_payload = {
        "dimension": int(mat.shape[0]),
        "trace": trace_val,
        "purity": purity_val,
        "real_matrix": (
            [[float(v.real) for v in row] for row in mat]
            if num_qubits <= MAX_DENSE_MATRIX_QUBITS
            else None
        ),
        "imag_matrix": (
            [[float(v.imag) for v in row] for row in mat]
            if num_qubits <= MAX_DENSE_MATRIX_QUBITS
            else None
        ),
    }

    return {
        "state_type": "density_matrix",
        "is_pure": False,
        "purity": purity_val,
        "norm": trace_val,
        "trace": trace_val,
        "is_normalized": abs(trace_val - 1.0) <= 1e-9,
        "basis_states": basis_states,
        "density_matrix": density_payload,
    }


def inspect_circuit_state(
    qc: QuantumCircuit,
    selected_qubits: list[int] | str | None = None,
    recorded_bitstring: str | None = None,
) -> dict[str, Any]:
    """Inspect the exact Qiskit quantum state of qc (full state or reduced subsystem)."""
    total_qubits = qc.num_qubits
    parsed_qubits = parse_qubit_selection(selected_qubits, total_qubits)
    inspected_qubits = parsed_qubits if parsed_qubits is not None else list(range(total_qubits))
    is_full_system = len(inspected_qubits) == total_qubits
    include_zero_states = len(inspected_qubits) <= 5

    has_measure = any(inst.operation.name == "measure" for inst in qc.data)

    if has_measure and recorded_bitstring is None:
        dm = _simulate_unconditional_density_matrix(qc, inspected_qubits)
        result = _serialize_density_matrix(
            dm,
            num_qubits=len(inspected_qubits),
            include_zero_states=include_zero_states,
        )
    else:
        full_sv = _simulate_pure_or_projected_statevector(
            qc,
            recorded_bitstring=recorded_bitstring,
        )
        if is_full_system:
            basis_states, sv_norm, purity = _serialize_statevector_basis(
                full_sv,
                num_qubits=total_qubits,
                include_zero_states=include_zero_states,
            )
            result = {
                "state_type": "statevector",
                "is_pure": True,
                "purity": purity,
                "norm": sv_norm,
                "trace": purity,
                "is_normalized": abs(sv_norm - 1.0) <= 1e-9,
                "basis_states": basis_states,
                "density_matrix": None,
            }
        else:
            traced_out = [i for i in range(total_qubits) if i not in inspected_qubits]
            reduced_dm = partial_trace(full_sv, traced_out)
            result = _serialize_density_matrix(
                reduced_dm,
                num_qubits=len(inspected_qubits),
                include_zero_states=include_zero_states,
            )

    inspected_labels = _get_qubit_labels(qc, inspected_qubits)
    total_basis_dimension = 1 << len(inspected_qubits)

    return {
        "total_qubits": total_qubits,
        "inspected_qubits": inspected_qubits,
        "inspected_qubit_labels": inspected_labels,
        "total_basis_states": total_basis_dimension,
        "non_zero_basis_states": sum(
            1 for state in result["basis_states"] if state["probability"] > DEFAULT_ZERO_THRESHOLD
        ),
        "bit_order": "MSB-first (leftmost bit = highest inspected qubit index, rightmost bit = lowest)",
        **result,
    }


def inspect_game_session_state(
    game_id: str,
    engine: Any,
    selected_qubits: list[int] | str | None = None,
) -> dict[str, Any]:
    """Inspect quantum state strictly for a single game session without cross-session leakage."""
    qc: QuantumCircuit = engine.qc
    latest_bitstring: str | None = None
    if engine.measurement_results:
        latest_bitstring = engine.measurement_results[-1]["bitstring"]

    inspection = inspect_circuit_state(
        qc=qc,
        selected_qubits=selected_qubits,
        recorded_bitstring=latest_bitstring,
    )

    touched_in_qc: set[int] = set()
    for inst in qc.data:
        if inst.operation.name == "barrier":
            continue
        for qubit in inst.qubits:
            touched_in_qc.add(qc.find_bit(qubit).index)

    all_labels = _get_qubit_labels(qc, list(range(qc.num_qubits)))
    qubit_metadata: list[dict[str, Any]] = []
    for idx, label in enumerate(all_labels):
        is_cell_qubit = idx < engine.NUM_CELLS
        qubit_metadata.append(
            {
                "index": idx,
                "label": label,
                "register_type": "cell" if is_cell_qubit else "ancilla_move",
                "cell_index": idx if is_cell_qubit else None,
                "move_number": (idx - engine.NUM_CELLS + 1) if not is_cell_qubit else None,
                "active_in_circuit": idx in touched_in_qc,
            }
        )

    return {
        "game_id": game_id,
        **inspection,
        "qubit_metadata": qubit_metadata,
        "measurement_results": list(engine.measurement_results),
        "game_summary": {
            "current_player": engine.current_player,
            "move_count": engine.move_count,
            "winner": engine.winner,
            "game_over": engine.winner is not None,
            "active_entanglement_edges": engine.graph.number_of_edges(),
            "classical_marks": list(engine.board),
        },
    }
