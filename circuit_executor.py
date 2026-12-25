"""Step-by-step Qiskit circuit execution timeline and intermediate state inspection."""

from __future__ import annotations

from typing import Any

from qiskit import QuantumCircuit

from state_inspector import _get_qubit_labels, inspect_circuit_state

MAX_FOCUSED_ACTIVE_QUBITS = 6


def _describe_operation(
    gate_upper: str,
    target_label: str,
    control_label: str | None,
    clbit_label: str | None,
) -> str:
    """Return a beginner-friendly explanation of a single Qiskit operation."""
    if gate_upper == "H":
        return (
            f"Hadamard (H) puts move ancilla {target_label} into an equal 50/50 "
            "superposition (|0⟩ + |1⟩)/√2 so the move spans two cells at once."
        )
    if gate_upper == "CX":
        return (
            f"Controlled-NOT (CX) entangles control {control_label} with target "
            f"{target_label}: whenever {control_label} is |1⟩, {target_label} flips."
        )
    if gate_upper == "X":
        return (
            f"Pauli-X flips {target_label} (|0⟩ ↔ |1⟩), inverting the ancilla branch "
            "so the second cell activates on the opposite superposition state."
        )
    if gate_upper == "MEASURE":
        return (
            f"Non-unitary measurement collapses cell qubit {target_label} onto a "
            f"classical bit ({clbit_label}) via StatevectorSampler (shots=1)."
        )
    return f"Applies {gate_upper} gate to {target_label}."


def _non_barrier_instructions(qc: QuantumCircuit) -> list[Any]:
    return [inst for inst in qc.data if inst.operation.name != "barrier"]


def extract_operation_history(qc: QuantumCircuit) -> list[dict[str, Any]]:
    """Build a sequential record of every Qiskit operation and cumulative circuit depth."""
    instructions = _non_barrier_instructions(qc)
    prefix_qc = QuantumCircuit(*qc.qregs, *qc.cregs)
    operations: list[dict[str, Any]] = []

    for op_num, inst in enumerate(instructions, start=1):
        op = inst.operation
        gate_raw = op.name.lower()
        gate_upper = gate_raw.upper()
        q_indices = [qc.find_bit(q).index for q in inst.qubits]
        c_indices = [qc.find_bit(c).index for c in inst.clbits]

        prefix_qc.append(op, inst.qubits, inst.clbits)
        depth_after = int(prefix_qc.depth())

        is_unitary = gate_raw != "measure"
        control_qubit: int | None = None
        control_label: str | None = None

        if gate_raw in ("cx", "cz", "cy", "swap") and len(q_indices) >= 2:
            control_qubit = q_indices[0]
            target_qubit = q_indices[1]
            control_label = _get_qubit_labels(qc, [control_qubit])[0]
            target_label = _get_qubit_labels(qc, [target_qubit])[0]
        else:
            target_qubit = q_indices[0]
            target_label = _get_qubit_labels(qc, [target_qubit])[0]

        clbit: int | None = c_indices[0] if c_indices else None
        clbit_label: str | None = f"c{clbit}" if clbit is not None else None
        affected_labels = _get_qubit_labels(qc, q_indices)

        operations.append(
            {
                "operation_number": op_num,
                "gate_name": gate_upper,
                "is_unitary": is_unitary,
                "operation_category": (
                    "unitary_gate" if is_unitary else "non_unitary_measurement"
                ),
                "target_qubit": target_qubit,
                "target_label": target_label,
                "control_qubit": control_qubit,
                "control_label": control_label,
                "clbit": clbit,
                "clbit_label": clbit_label,
                "affected_qubits": q_indices,
                "affected_qubit_labels": affected_labels,
                "circuit_depth": depth_after,
                "description": _describe_operation(
                    gate_upper, target_label, control_label, clbit_label
                ),
            }
        )

    return operations


def build_prefix_circuit(qc: QuantumCircuit, step: int) -> QuantumCircuit:
    """Construct an exact Qiskit QuantumCircuit containing the first `step` operations."""
    instructions = _non_barrier_instructions(qc)
    if not (0 <= step <= len(instructions)):
        raise ValueError(f"Step {step} is out of range (0-{len(instructions)}).")

    prefix_qc = QuantumCircuit(*qc.qregs, *qc.cregs)
    for inst in instructions[:step]:
        prefix_qc.append(inst.operation, inst.qubits, inst.clbits)
    return prefix_qc


def get_circuit_execution_timeline(game_id: str, engine: Any) -> dict[str, Any]:
    """Return the full Qiskit circuit diagram and sequential operation history for a session."""
    qc: QuantumCircuit = engine.qc
    operations = extract_operation_history(qc)
    return {
        "game_id": game_id,
        "total_operations": len(operations),
        "num_qubits": qc.num_qubits,
        "num_clbits": qc.num_clbits,
        "total_depth": int(qc.depth()),
        "circuit_diagram": str(qc.draw(output="text")),
        "operations": operations,
    }


def _touched_qubits(qc: QuantumCircuit) -> list[int]:
    touched: set[int] = set()
    for inst in _non_barrier_instructions(qc):
        for q in inst.qubits:
            touched.add(qc.find_bit(q).index)
    return sorted(touched)


def inspect_execution_step(
    game_id: str,
    engine: Any,
    step: int,
    selected_qubits: list[int] | str | None = None,
) -> dict[str, Any]:
    """Inspect Qiskit before-and-after quantum states at execution step `step`."""
    qc: QuantumCircuit = engine.qc
    operations = extract_operation_history(qc)
    total_ops = len(operations)

    if not (0 <= step <= total_ops):
        raise ValueError(f"Step {step} is out of range (0-{total_ops}).")

    latest_bitstring: str | None = (
        engine.measurement_results[-1]["bitstring"] if engine.measurement_results else None
    )

    prefix_after = build_prefix_circuit(qc, step)
    prefix_before = build_prefix_circuit(qc, step - 1) if step > 0 else None

    if selected_qubits is not None and (
        not isinstance(selected_qubits, str) or selected_qubits.strip()
    ):
        focus_qubits = selected_qubits
        focus_mode = "custom_qubits"
    else:
        active_at_step = _touched_qubits(prefix_after)
        if 1 <= len(active_at_step) <= MAX_FOCUSED_ACTIVE_QUBITS:
            focus_qubits = active_at_step
            focus_mode = "active_subsystem"
        elif len(active_at_step) == 0:
            focus_qubits = [0, 1] if qc.num_qubits >= 2 else None
            focus_mode = "initial_subsystem"
        else:
            focus_qubits = None
            focus_mode = "full_system"

    after_state = inspect_circuit_state(
        prefix_after,
        selected_qubits=focus_qubits,
        recorded_bitstring=latest_bitstring,
    )

    before_state: dict[str, Any] | None = None
    if prefix_before is not None:
        before_state = inspect_circuit_state(
            prefix_before,
            selected_qubits=focus_qubits,
            recorded_bitstring=latest_bitstring,
        )

    current_op = operations[step - 1] if step > 0 else None
    if current_op is None:
        transition_note = (
            "Initial register state: all cell and ancilla qubits start in |0⟩."
        )
    elif current_op["is_unitary"]:
        transition_note = (
            f"Unitary evolution ({current_op['gate_name']}): reversible transformation "
            "preserving state norm (= 1.0) and global coherence."
        )
    else:
        transition_note = (
            f"Non-unitary measurement ({current_op['gate_name']}): collapses "
            f"{current_op['target_label']} onto its sampled classical outcome."
        )

    return {
        "game_id": game_id,
        "step": step,
        "total_operations": total_ops,
        "focus_mode": focus_mode,
        "current_operation": current_op,
        "transition_note": transition_note,
        "prefix_circuit_diagram": str(prefix_after.draw(output="text")),
        "before_state": before_state,
        "after_state": after_state,
    }
