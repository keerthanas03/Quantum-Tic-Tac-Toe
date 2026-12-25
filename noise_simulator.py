"""Qiskit Kraus-channel Quantum Noise and Decoherence Simulator."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from qiskit import QuantumCircuit
from qiskit.quantum_info import DensityMatrix, Kraus, partial_trace, state_fidelity

from bloch_sphere import compute_bloch_from_density_matrix
from state_inspector import (
    DEFAULT_ZERO_THRESHOLD,
    MAX_DENSE_MATRIX_QUBITS,
    MAX_REDUCED_SUBSET_QUBITS,
    _dephase_density_matrix,
    _get_qubit_labels,
    _simulate_pure_or_projected_statevector,
    parse_qubit_selection,
)

NOISE_CHANNELS: dict[str, dict[str, str]] = {
    "bit_flip": {
        "name": "Bit-Flip Channel",
        "parameter_name": "p",
        "description": (
            "Applies Pauli-X with probability p: ρ → (1−p)ρ + p XρX. "
            "Shrinks Bloch Y and Z components while leaving the X axis invariant."
        ),
    },
    "phase_flip": {
        "name": "Phase-Flip Channel",
        "parameter_name": "p",
        "description": (
            "Applies Pauli-Z with probability p: ρ → (1−p)ρ + p ZρZ. "
            "Destroys X/Y phase coherences (|+⟩ ↔ |−⟩) while leaving Z populations unchanged."
        ),
    },
    "depolarizing": {
        "name": "Depolarizing Channel",
        "parameter_name": "p",
        "description": (
            "Replaces the qubit with the maximally mixed state I/2 with probability p: "
            "ρ → (1−p)ρ + p(I/2). Shrinks the Bloch vector uniformly toward the origin."
        ),
    },
    "amplitude_damping": {
        "name": "Amplitude Damping (T₁ Energy Relaxation)",
        "parameter_name": "γ",
        "description": (
            "Models spontaneous energy decay |1⟩ → |0⟩ with probability γ. "
            "Pulls the Bloch vector upward toward the |0⟩ North Pole."
        ),
    },
    "phase_damping": {
        "name": "Phase Damping (T₂ Pure Dephasing)",
        "parameter_name": "λ",
        "description": (
            "Decays off-diagonal coherences by √(1−λ) without energy exchange. "
            "Shrinks the Bloch vector horizontally toward the Z axis."
        ),
    },
}


def build_kraus_channel(channel: str, probability: float) -> Kraus:
    """Validate channel & probability in [0, 1] and construct the exact Qiskit Kraus operator."""
    if not isinstance(probability, (int, float)) or math.isnan(probability) or math.isinf(probability):
        raise ValueError("Noise probability must be a finite number between 0.0 and 1.0.")
    p = float(probability)
    if not (0.0 <= p <= 1.0):
        raise ValueError(f"Noise probability must be between 0.0 and 1.0 (got {p}).")

    key = channel.strip().lower()
    if key not in NOISE_CHANNELS:
        raise ValueError(
            f"Unsupported noise channel '{channel}'. Supported: {', '.join(NOISE_CHANNELS)}."
        )

    ident = np.eye(2, dtype=complex)
    pauli_x = np.array([[0.0, 1.0], [1.0, 0.0]], dtype=complex)
    pauli_y = np.array([[0.0, -1.0j], [1.0j, 0.0]], dtype=complex)
    pauli_z = np.array([[1.0, 0.0], [0.0, -1.0]], dtype=complex)

    if key == "bit_flip":
        ops = [math.sqrt(1.0 - p) * ident, math.sqrt(p) * pauli_x]
    elif key == "phase_flip":
        ops = [math.sqrt(1.0 - p) * ident, math.sqrt(p) * pauli_z]
    elif key == "depolarizing":
        ops = [
            math.sqrt(max(0.0, 1.0 - 0.75 * p)) * ident,
            math.sqrt(0.25 * p) * pauli_x,
            math.sqrt(0.25 * p) * pauli_y,
            math.sqrt(0.25 * p) * pauli_z,
        ]
    elif key == "amplitude_damping":
        k0 = np.array([[1.0, 0.0], [0.0, math.sqrt(1.0 - p)]], dtype=complex)
        k1 = np.array([[0.0, math.sqrt(p)], [0.0, 0.0]], dtype=complex)
        ops = [k0, k1]
    else:  # phase_damping
        k0 = np.array([[1.0, 0.0], [0.0, math.sqrt(1.0 - p)]], dtype=complex)
        k1 = np.array([[0.0, 0.0], [0.0, math.sqrt(p)]], dtype=complex)
        ops = [k0, k1]

    return Kraus(ops)


def _sample_dm_counts(dm: DensityMatrix, shots: int, seed: int | None) -> dict[str, int]:
    """Sample counts from a Qiskit DensityMatrix with optional reproducibility seed."""
    dm_copy = DensityMatrix(dm.data.copy(), dims=dm.dims())
    if seed is not None:
        dm_copy.seed(seed)
    raw = dm_copy.sample_counts(shots=shots)
    return {str(k): int(v) for k, v in raw.items()}


def _serialize_dm_summary(dm: DensityMatrix, num_qubits: int) -> dict[str, Any]:
    mat = dm.data
    trace_val = float(dm.trace().real)
    purity_val = float(dm.purity().real)
    return {
        "dimension": int(mat.shape[0]),
        "trace": trace_val,
        "purity": purity_val,
        "is_pure": abs(purity_val - 1.0) <= 1e-6,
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


def _project_dm_bit(dm: DensityMatrix, local_idx: int, bit_val: int) -> DensityMatrix:
    """Project a local DensityMatrix onto |bit_val><bit_val| at local_idx and renormalize."""
    mat = dm.data.copy()
    dim = mat.shape[0]
    indices = np.arange(dim)
    keep = ((indices >> local_idx) & 1) == bit_val
    mat[~keep, :] = 0.0
    mat[:, ~keep] = 0.0
    tr = float(np.trace(mat).real)
    if tr <= DEFAULT_ZERO_THRESHOLD:
        return _dephase_density_matrix(dm, local_idx)
    return DensityMatrix(mat / tr)


def _evolve_gate_noise_on_active_qubits(
    qc: QuantumCircuit,
    active_qubits: list[int],
    kraus_op: Kraus,
    recorded_bitstring: str | None,
) -> tuple[DensityMatrix, DensityMatrix]:
    """Evolve both ideal and gate-noisy DensityMatrices across qc on active_qubits."""
    local_map = {g: l for l, g in enumerate(active_qubits)}
    num_active = len(active_qubits)
    ideal_dm = DensityMatrix.from_label("0" * num_active)
    noisy_dm = DensityMatrix.from_label("0" * num_active)
    num_clbits = qc.num_clbits

    for inst in qc.data:
        name = inst.operation.name
        if name == "barrier":
            continue
        if name == "measure":
            q_idx = qc.find_bit(inst.qubits[0]).index
            local_q = local_map[q_idx]
            if recorded_bitstring is not None:
                c_idx = qc.find_bit(inst.clbits[0]).index
                bit_val = int(recorded_bitstring[num_clbits - 1 - c_idx])
                ideal_dm = _project_dm_bit(ideal_dm, local_q, bit_val)
                noisy_dm = _project_dm_bit(noisy_dm, local_q, bit_val)
            else:
                ideal_dm = _dephase_density_matrix(ideal_dm, local_q)
                noisy_dm = _dephase_density_matrix(noisy_dm, local_q)
        else:
            qargs = [local_map[qc.find_bit(q).index] for q in inst.qubits]
            ideal_dm = ideal_dm.evolve(inst.operation, qargs=qargs)
            noisy_dm = noisy_dm.evolve(inst.operation, qargs=qargs)
            # Apply single-qubit noise channel to each qubit touched by the gate.
            for local_q in qargs:
                noisy_dm = noisy_dm.evolve(kraus_op, qargs=[local_q])

    return ideal_dm, noisy_dm


def _build_probe_circuit(probe_type: str) -> QuantumCircuit:
    """Create a standard 2-qubit probe circuit when user selects a reference probe."""
    qc = QuantumCircuit(2)
    if probe_type == "superposition":
        qc.h(0)
    elif probe_type == "bell":
        qc.h(0)
        qc.cx(0, 1)
    return qc


def simulate_noise_experiment(
    qc: QuantumCircuit,
    channel: str,
    probability: float,
    qubits: list[int] | str | None = None,
    bloch_qubit: int | None = None,
    shots: int = 1000,
    seed: int | None = None,
    recorded_bitstring: str | None = None,
) -> dict[str, Any]:
    """Run an isolated ideal vs noisy Qiskit simulation using Kraus quantum channels."""
    if not (1 <= shots <= 100_000):
        raise ValueError("shots must be between 1 and 100,000.")
    if seed is not None and seed < 0:
        raise ValueError("seed must be a non-negative integer.")

    kraus_op = build_kraus_channel(channel, probability)
    channel_key = channel.strip().lower()
    channel_meta = NOISE_CHANNELS[channel_key]

    parsed_qubits = parse_qubit_selection(qubits, qc.num_qubits)
    touched: set[int] = set()
    for inst in qc.data:
        if inst.operation.name == "barrier":
            continue
        for q in inst.qubits:
            touched.add(qc.find_bit(q).index)

    if parsed_qubits is None:
        cell_touched = sorted(idx for idx in touched if idx < 9)
        target_qubits = (
            cell_touched[:MAX_REDUCED_SUBSET_QUBITS]
            if cell_touched
            else ([0, 1] if qc.num_qubits >= 2 else [0])
        )
    else:
        if len(parsed_qubits) > MAX_REDUCED_SUBSET_QUBITS:
            raise ValueError(
                f"Noise simulator supports 1 to {MAX_REDUCED_SUBSET_QUBITS} measured qubits."
            )
        target_qubits = parsed_qubits

    resolved_bloch_q = target_qubits[0] if bloch_qubit is None else bloch_qubit
    if not (0 <= resolved_bloch_q < qc.num_qubits):
        raise ValueError(
            f"bloch_qubit {resolved_bloch_q} is out of range (0-{qc.num_qubits - 1})."
        )

    union_active = sorted(touched | set(target_qubits) | {resolved_bloch_q})

    if len(union_active) <= MAX_REDUCED_SUBSET_QUBITS:
        application_mode = "gate_level_kraus"
        ideal_active_dm, noisy_active_dm = _evolve_gate_noise_on_active_qubits(
            qc=qc,
            active_qubits=union_active,
            kraus_op=kraus_op,
            recorded_bitstring=recorded_bitstring,
        )
        local_map = {g: l for l, g in enumerate(union_active)}

        # If circuit had 0 gates on target qubits, still demonstrate channel on idle qubits!
        if not touched:
            for g_q in union_active:
                noisy_active_dm = noisy_active_dm.evolve(kraus_op, qargs=[local_map[g_q]])

        trace_out_measure = [local_map[g] for g in union_active if g not in target_qubits]
        ideal_sub_dm = (
            partial_trace(ideal_active_dm, trace_out_measure)
            if trace_out_measure
            else ideal_active_dm
        )
        noisy_sub_dm = (
            partial_trace(noisy_active_dm, trace_out_measure)
            if trace_out_measure
            else noisy_active_dm
        )

        trace_out_bloch = [local_map[g] for g in union_active if g != resolved_bloch_q]
        ideal_bloch_dm = (
            partial_trace(ideal_active_dm, trace_out_bloch)
            if trace_out_bloch
            else ideal_active_dm
        )
        noisy_bloch_dm = (
            partial_trace(noisy_active_dm, trace_out_bloch)
            if trace_out_bloch
            else noisy_active_dm
        )
    else:
        application_mode = "reduced_state_kraus"
        full_sv = _simulate_pure_or_projected_statevector(qc, recorded_bitstring)
        traced_measure = [i for i in range(qc.num_qubits) if i not in target_qubits]
        ideal_sub_dm = partial_trace(full_sv, traced_measure)
        noisy_sub_dm = DensityMatrix(ideal_sub_dm.data.copy(), dims=ideal_sub_dm.dims())
        for local_idx in range(len(target_qubits)):
            noisy_sub_dm = noisy_sub_dm.evolve(kraus_op, qargs=[local_idx])

        traced_bloch = [i for i in range(qc.num_qubits) if i != resolved_bloch_q]
        ideal_bloch_dm = partial_trace(full_sv, traced_bloch)
        noisy_bloch_dm = ideal_bloch_dm.evolve(kraus_op, qargs=[0])

    ideal_probs_raw = {str(k): float(v) for k, v in ideal_sub_dm.probabilities_dict().items()}
    noisy_probs_raw = {str(k): float(v) for k, v in noisy_sub_dm.probabilities_dict().items()}

    ideal_counts = _sample_dm_counts(ideal_sub_dm, shots=shots, seed=seed)
    noisy_counts = _sample_dm_counts(
        noisy_sub_dm,
        shots=shots,
        seed=(seed + 1 if seed is not None else None),
    )

    num_measured = len(target_qubits)
    if num_measured <= 4:
        all_keys = [format(i, f"0{num_measured}b") for i in range(1 << num_measured)]
    else:
        all_keys = sorted(
            {
                k
                for k, v in ideal_probs_raw.items()
                if v > DEFAULT_ZERO_THRESHOLD
            }
            | {
                k
                for k, v in noisy_probs_raw.items()
                if v > DEFAULT_ZERO_THRESHOLD
            }
            | set(ideal_counts.keys())
            | set(noisy_counts.keys())
        )

    outcomes: list[dict[str, Any]] = []
    tvd_sum = 0.0
    for key in all_keys:
        ip = float(ideal_probs_raw.get(key, 0.0))
        np_val = float(noisy_probs_raw.get(key, 0.0))
        ic = int(ideal_counts.get(key, 0))
        nc = int(noisy_counts.get(key, 0))
        tvd_sum += abs(ip - np_val)
        outcomes.append(
            {
                "binary": key,
                "ket": f"|{key}⟩",
                "ideal_probability": ip,
                "noisy_probability": np_val,
                "probability_delta": np_val - ip,
                "ideal_count": ic,
                "noisy_count": nc,
                "ideal_frequency": ic / shots,
                "noisy_frequency": nc / shots,
            }
        )

    fidelity_val = float(state_fidelity(ideal_sub_dm, noisy_sub_dm))
    ideal_bloch = compute_bloch_from_density_matrix(ideal_bloch_dm)
    noisy_bloch = compute_bloch_from_density_matrix(noisy_bloch_dm)

    ideal_dm_summary = _serialize_dm_summary(ideal_sub_dm, num_measured)
    noisy_dm_summary = _serialize_dm_summary(noisy_sub_dm, num_measured)

    return {
        "session_mutated": False,
        "channel": channel_key,
        "channel_name": channel_meta["name"],
        "parameter_name": channel_meta["parameter_name"],
        "channel_description": channel_meta["description"],
        "probability": float(probability),
        "shots": shots,
        "seed": seed,
        "application_mode": application_mode,
        "measured_qubits": target_qubits,
        "measured_qubit_labels": _get_qubit_labels(qc, target_qubits),
        "bloch_qubit": resolved_bloch_q,
        "bloch_qubit_label": _get_qubit_labels(qc, [resolved_bloch_q])[0],
        "state_fidelity": fidelity_val,
        "purity_drop": ideal_dm_summary["purity"] - noisy_dm_summary["purity"],
        "total_variation_distance": 0.5 * tvd_sum,
        "ideal": {
            "density_matrix": ideal_dm_summary,
            "bloch": ideal_bloch,
            "counts": {k: int(ideal_counts.get(k, 0)) for k in all_keys},
            "frequencies": {k: int(ideal_counts.get(k, 0)) / shots for k in all_keys},
            "probabilities": {k: float(ideal_probs_raw.get(k, 0.0)) for k in all_keys},
        },
        "noisy": {
            "density_matrix": noisy_dm_summary,
            "bloch": noisy_bloch,
            "counts": {k: int(noisy_counts.get(k, 0)) for k in all_keys},
            "frequencies": {k: int(noisy_counts.get(k, 0)) / shots for k in all_keys},
            "probabilities": {k: float(noisy_probs_raw.get(k, 0.0)) for k in all_keys},
        },
        "outcomes": outcomes,
    }


def run_session_noise_experiment(
    game_id: str,
    engine: Any,
    channel: str,
    probability: float,
    qubits: list[int] | str | None = None,
    bloch_qubit: int | None = None,
    shots: int = 1000,
    seed: int | None = None,
    source: str = "session",
) -> dict[str, Any]:
    """Run an isolated ideal vs noisy experiment on a game session or reference probe."""
    if source == "session":
        qc = engine.qc
        latest_bitstring = (
            engine.measurement_results[-1]["bitstring"] if engine.measurement_results else None
        )
        result = simulate_noise_experiment(
            qc=qc,
            channel=channel,
            probability=probability,
            qubits=qubits,
            bloch_qubit=bloch_qubit,
            shots=shots,
            seed=seed,
            recorded_bitstring=latest_bitstring,
        )
    elif source in ("superposition", "bell"):
        probe_qc = _build_probe_circuit(source)
        probe_qubits = [0] if source == "superposition" else [0, 1]
        result = simulate_noise_experiment(
            qc=probe_qc,
            channel=channel,
            probability=probability,
            qubits=probe_qubits,
            bloch_qubit=0,
            shots=shots,
            seed=seed,
            recorded_bitstring=None,
        )
    else:
        raise ValueError("source must be 'session', 'superposition', or 'bell'.")

    return {
        "game_id": game_id,
        "source": source,
        **result,
    }
