"""Isolated Quantum Experiment Studio service powered by Qiskit v2.x."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import datetime, timezone
import threading
from typing import Any
from uuid import uuid4

from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister
from qiskit.primitives import StatevectorSampler
from qiskit.quantum_info import DensityMatrix, Statevector, partial_trace, state_fidelity

from bloch_sphere import compute_bloch_from_density_matrix
from noise_simulator import NOISE_CHANNELS, build_kraus_channel
from state_inspector import (
    DEFAULT_ZERO_THRESHOLD,
    _serialize_density_matrix,
    _serialize_statevector_basis,
)

MIN_QUBITS = 1
MAX_QUBITS = 8
MAX_GATES = 64
MIN_SHOTS = 1
MAX_SHOTS = 100_000

SUPPORTED_INITIAL_STATES: dict[str, dict[str, str]] = {
    "0": {"label": "|0⟩", "description": "Computational ground state |0⟩ (Z = +1)."},
    "1": {"label": "|1⟩", "description": "Computational excited state |1⟩ (Z = −1)."},
    "+": {"label": "|+⟩", "description": "Equal superposition (|0⟩ + |1⟩)/√2 (X = +1)."},
    "-": {"label": "|−⟩", "description": "Anti-phase superposition (|0⟩ − |1⟩)/√2 (X = −1)."},
    "+i": {"label": "|+i⟩", "description": "Circular superposition (|0⟩ + i|1⟩)/√2 (Y = +1)."},
    "-i": {"label": "|−i⟩", "description": "Circular superposition (|0⟩ − i|1⟩)/√2 (Y = −1)."},
}

SUPPORTED_GATES: dict[str, dict[str, Any]] = {
    "H": {
        "name": "Hadamard",
        "arity": 1,
        "category": "superposition",
        "description": "Creates equal superposition: |0⟩ → |+⟩, |1⟩ → |−⟩.",
    },
    "X": {
        "name": "Pauli-X",
        "arity": 1,
        "category": "pauli",
        "description": "Bit-flip gate (π rotation around X): |0⟩ ↔ |1⟩.",
    },
    "Y": {
        "name": "Pauli-Y",
        "arity": 1,
        "category": "pauli",
        "description": "Bit + phase flip (π rotation around Y).",
    },
    "Z": {
        "name": "Pauli-Z",
        "arity": 1,
        "category": "pauli",
        "description": "Phase-flip gate (π rotation around Z): |+⟩ ↔ |−⟩.",
    },
    "S": {
        "name": "Phase (S)",
        "arity": 1,
        "category": "phase",
        "description": "π/2 Z-rotation (√Z): maps |+⟩ → |+i⟩.",
    },
    "T": {
        "name": "π/8 (T)",
        "arity": 1,
        "category": "phase",
        "description": "π/4 Z-rotation (√S): non-Clifford phase gate.",
    },
    "CX": {
        "name": "Controlled-NOT (CNOT)",
        "arity": 2,
        "category": "entangling",
        "description": "Flips target qubit when control qubit is |1⟩, creating entanglement.",
    },
    "CZ": {
        "name": "Controlled-Z",
        "arity": 2,
        "category": "entangling",
        "description": "Applies phase flip Z on target when control is |1⟩.",
    },
    "SWAP": {
        "name": "SWAP",
        "arity": 2,
        "category": "entangling",
        "description": "Exchanges the quantum states of two qubits.",
    },
}

SUPPORTED_MEASUREMENT_BASES: dict[str, str] = {
    "Z": "Computational basis {|0⟩, |1⟩} (direct Z readout).",
    "X": "Hadamard basis {|+⟩, |−⟩} (applies H before readout).",
    "Y": "Circular basis {|+i⟩, |−i⟩} (applies S† then H before readout).",
}


class ExperimentNotFoundError(KeyError):
    """Raised when a requested saved experiment ID does not exist."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def validate_experiment_config(raw_config: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize an experiment configuration without allowing arbitrary code."""
    if not isinstance(raw_config, dict):
        raise ValueError("Experiment configuration must be a JSON object.")

    num_qubits = raw_config.get("num_qubits", 2)
    if isinstance(num_qubits, bool) or not isinstance(num_qubits, int):
        raise ValueError("num_qubits must be an integer.")
    if not (MIN_QUBITS <= num_qubits <= MAX_QUBITS):
        raise ValueError(f"num_qubits must be between {MIN_QUBITS} and {MAX_QUBITS}.")

    raw_init = raw_config.get("initial_states")
    if raw_init is None:
        initial_states = ["0"] * num_qubits
    else:
        if not isinstance(raw_init, list) or len(raw_init) != num_qubits:
            raise ValueError(
                f"initial_states must be a list of length {num_qubits} matching num_qubits."
            )
        initial_states = []
        for idx, st in enumerate(raw_init):
            if not isinstance(st, str) or st.strip() not in SUPPORTED_INITIAL_STATES:
                raise ValueError(
                    f"Unsupported initial state '{st}' for qubit q{idx}. "
                    f"Allowed: {', '.join(SUPPORTED_INITIAL_STATES)}."
                )
            initial_states.append(st.strip())

    raw_gates = raw_config.get("gate_sequence") or []
    if not isinstance(raw_gates, list):
        raise ValueError("gate_sequence must be a list of gate operations.")
    if len(raw_gates) > MAX_GATES:
        raise ValueError(f"gate_sequence supports at most {MAX_GATES} operations.")

    gate_sequence: list[dict[str, Any]] = []
    for step_idx, raw_op in enumerate(raw_gates, start=1):
        if not isinstance(raw_op, dict):
            raise ValueError(f"Gate operation #{step_idx} must be an object.")

        gate_raw = raw_op.get("gate")
        if not isinstance(gate_raw, str):
            raise ValueError(f"Gate operation #{step_idx} is missing a valid 'gate' name.")
        gate_name = gate_raw.strip().upper()
        if gate_name not in SUPPORTED_GATES:
            raise ValueError(
                f"Unsupported gate '{gate_raw}' at step #{step_idx}. "
                f"Supported gates: {', '.join(SUPPORTED_GATES)}."
            )

        arity = SUPPORTED_GATES[gate_name]["arity"]
        target = raw_op.get("target")
        control = raw_op.get("control")

        if isinstance(target, bool) or not isinstance(target, int):
            raise ValueError(f"Gate {gate_name} at step #{step_idx} requires an integer target qubit.")
        if not (0 <= target < num_qubits):
            raise ValueError(
                f"Target qubit {target} at step #{step_idx} is out of range (0-{num_qubits - 1})."
            )

        if arity == 1:
            if control is not None:
                raise ValueError(
                    f"Single-qubit gate {gate_name} at step #{step_idx} cannot specify a control qubit."
                )
            gate_sequence.append({"gate": gate_name, "target": target, "control": None})
        else:
            if num_qubits < 2:
                raise ValueError(
                    f"Two-qubit gate {gate_name} at step #{step_idx} requires at least 2 qubits."
                )
            if isinstance(control, bool) or not isinstance(control, int):
                raise ValueError(
                    f"Two-qubit gate {gate_name} at step #{step_idx} requires an integer control qubit."
                )
            if not (0 <= control < num_qubits):
                raise ValueError(
                    f"Control qubit {control} at step #{step_idx} is out of range (0-{num_qubits - 1})."
                )
            if control == target:
                raise ValueError(
                    f"Two-qubit gate {gate_name} at step #{step_idx} requires distinct control and target qubits."
                )
            gate_sequence.append({"gate": gate_name, "target": target, "control": control})

    basis_raw = raw_config.get("measurement_basis", "Z")
    if not isinstance(basis_raw, str):
        raise ValueError("measurement_basis must be 'Z', 'X', or 'Y'.")
    measurement_basis = basis_raw.strip().upper()
    if measurement_basis not in SUPPORTED_MEASUREMENT_BASES:
        raise ValueError(
            f"Unsupported measurement_basis '{basis_raw}'. Supported: Z, X, Y."
        )

    shots = raw_config.get("shots", 1000)
    if isinstance(shots, bool) or not isinstance(shots, int):
        raise ValueError("shots must be an integer.")
    if not (MIN_SHOTS <= shots <= MAX_SHOTS):
        raise ValueError(f"shots must be between {MIN_SHOTS} and {MAX_SHOTS:,}.")

    seed = raw_config.get("seed")
    if seed is not None:
        if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
            raise ValueError("seed must be a non-negative integer or null.")

    raw_measured = raw_config.get("measured_qubits")
    if raw_measured is None or raw_measured == []:
        measured_qubits = list(range(num_qubits))
    else:
        if not isinstance(raw_measured, list):
            raise ValueError("measured_qubits must be a list of qubit indices.")
        cleaned: list[int] = []
        for q_idx in raw_measured:
            if isinstance(q_idx, bool) or not isinstance(q_idx, int):
                raise ValueError("measured_qubits must contain integers.")
            if not (0 <= q_idx < num_qubits):
                raise ValueError(
                    f"Measured qubit {q_idx} is out of range (0-{num_qubits - 1})."
                )
            if q_idx not in cleaned:
                cleaned.append(q_idx)
        measured_qubits = sorted(cleaned)

    raw_noise = raw_config.get("noise")
    if raw_noise is None:
        noise = {"enabled": False, "channel": "depolarizing", "probability": 0.1}
    else:
        if not isinstance(raw_noise, dict):
            raise ValueError("noise must be an object.")
        enabled = bool(raw_noise.get("enabled", False))
        channel_raw = str(raw_noise.get("channel", "depolarizing")).strip().lower()
        probability_raw = raw_noise.get("probability", 0.1)
        # Validate channel and probability strictly even when toggled off so invalid payloads fail early.
        build_kraus_channel(channel_raw, probability_raw)
        noise = {
            "enabled": enabled,
            "channel": channel_raw,
            "probability": float(probability_raw),
        }

    return {
        "num_qubits": num_qubits,
        "initial_states": initial_states,
        "gate_sequence": gate_sequence,
        "measurement_basis": measurement_basis,
        "shots": shots,
        "seed": seed,
        "measured_qubits": measured_qubits,
        "noise": noise,
    }


def _apply_initial_state_gates(qc: QuantumCircuit, initial_states: list[str]) -> None:
    """Append exact basis preparation gates for each qubit's chosen initial state."""
    for idx, st in enumerate(initial_states):
        if st == "1":
            qc.x(idx)
        elif st == "+":
            qc.h(idx)
        elif st == "-":
            qc.x(idx)
            qc.h(idx)
        elif st == "+i":
            qc.h(idx)
            qc.s(idx)
        elif st == "-i":
            qc.x(idx)
            qc.h(idx)
            qc.s(idx)


def _append_gate_op(qc: QuantumCircuit, op: dict[str, Any]) -> None:
    """Append one validated gate operation onto a Qiskit QuantumCircuit."""
    gate = op["gate"]
    target = op["target"]
    control = op["control"]

    if gate == "H":
        qc.h(target)
    elif gate == "X":
        qc.x(target)
    elif gate == "Y":
        qc.y(target)
    elif gate == "Z":
        qc.z(target)
    elif gate == "S":
        qc.s(target)
    elif gate == "T":
        qc.t(target)
    elif gate == "CX":
        qc.cx(control, target)
    elif gate == "CZ":
        qc.cz(control, target)
    elif gate == "SWAP":
        qc.swap(control, target)
    else:
        raise ValueError(f"Unsupported gate '{gate}'.")


def _build_experiment_circuits(config: dict[str, Any]) -> tuple[QuantumCircuit, QuantumCircuit, QuantumCircuit]:
    """Return (init_qc, user_qc, full_preview_qc) from a validated config."""
    num_qubits = config["num_qubits"]
    qreg = QuantumRegister(num_qubits, "q")

    init_qc = QuantumCircuit(qreg)
    _apply_initial_state_gates(init_qc, config["initial_states"])

    user_qc = QuantumCircuit(qreg)
    for op in config["gate_sequence"]:
        _append_gate_op(user_qc, op)

    preview_qc = QuantumCircuit(qreg)
    if any(st != "0" for st in config["initial_states"]):
        _apply_initial_state_gates(preview_qc, config["initial_states"])
        preview_qc.barrier()
    for op in config["gate_sequence"]:
        _append_gate_op(preview_qc, op)

    return init_qc, user_qc, preview_qc


def preview_experiment_circuit(raw_config: dict[str, Any]) -> dict[str, Any]:
    """Validate config and return Qiskit circuit diagram and structured operations."""
    config = validate_experiment_config(raw_config)
    _, user_qc, preview_qc = _build_experiment_circuits(config)

    operations = []
    for idx, op in enumerate(config["gate_sequence"], start=1):
        gate = op["gate"]
        target = op["target"]
        control = op["control"]
        operations.append(
            {
                "step": idx,
                "gate": gate,
                "arity": SUPPORTED_GATES[gate]["arity"],
                "target": target,
                "target_label": f"q{target}",
                "control": control,
                "control_label": f"q{control}" if control is not None else None,
                "description": SUPPORTED_GATES[gate]["description"],
            }
        )

    return {
        "valid": True,
        "num_qubits": config["num_qubits"],
        "initial_states": config["initial_states"],
        "gate_count": len(config["gate_sequence"]),
        "user_depth": int(user_qc.depth()),
        "total_depth": int(preview_qc.depth()),
        "circuit_diagram": str(preview_qc.draw(output="text")),
        "operations": operations,
    }


def _apply_basis_rotation_circuit(
    num_qubits: int,
    measured_qubits: list[int],
    basis: str,
) -> QuantumCircuit:
    rot_qc = QuantumCircuit(num_qubits)
    if basis == "X":
        for q_idx in measured_qubits:
            rot_qc.h(q_idx)
    elif basis == "Y":
        for q_idx in measured_qubits:
            rot_qc.sdg(q_idx)
            rot_qc.h(q_idx)
    return rot_qc


def _sample_statevector_or_dm(
    ideal_sv: Statevector,
    final_dm: DensityMatrix,
    user_qc: QuantumCircuit,
    init_qc: QuantumCircuit,
    config: dict[str, Any],
    noise_enabled: bool,
) -> tuple[dict[str, float], dict[str, int], str]:
    """Compute exact theoretical probabilities and sample repeated measurement shots."""
    num_qubits = config["num_qubits"]
    measured_qubits = config["measured_qubits"]
    basis = config["measurement_basis"]
    shots = config["shots"]
    seed = config["seed"]

    rot_qc = _apply_basis_rotation_circuit(num_qubits, measured_qubits, basis)

    if not noise_enabled:
        rotated_sv = ideal_sv.evolve(rot_qc) if len(rot_qc.data) > 0 else ideal_sv
        raw_theo = rotated_sv.probabilities_dict(qargs=measured_qubits)
        theoretical_probs = {
            str(k): float(v)
            for k, v in raw_theo.items()
            if float(v) > DEFAULT_ZERO_THRESHOLD
        }

        if seed is None:
            # Execute via Qiskit StatevectorSampler on the combined circuit + basis rotation.
            sim_qc = QuantumCircuit(num_qubits)
            if len(init_qc.data) > 0:
                sim_qc.compose(init_qc, inplace=True)
            if len(user_qc.data) > 0:
                sim_qc.compose(user_qc, inplace=True)
            if len(rot_qc.data) > 0:
                sim_qc.compose(rot_qc, inplace=True)
            creg = ClassicalRegister(len(measured_qubits), "c")
            sim_qc.add_register(creg)
            sim_qc.measure(measured_qubits, creg)

            sampler = StatevectorSampler()
            result = sampler.run([sim_qc], shots=shots).result()
            raw_counts = result[0].data.c.get_counts()
            sampler_backend = "Qiskit StatevectorSampler"
        else:
            sv_copy = Statevector(rotated_sv.data.copy(), dims=rotated_sv.dims())
            sv_copy.seed(seed)
            raw_counts = sv_copy.sample_counts(shots=shots, qargs=measured_qubits)
            sampler_backend = "Qiskit Seeded Statevector.sample_counts"

        observed_counts = {str(k): int(v) for k, v in raw_counts.items()}
        return theoretical_probs, observed_counts, sampler_backend

    rotated_dm = final_dm.evolve(rot_qc) if len(rot_qc.data) > 0 else final_dm
    raw_theo = rotated_dm.probabilities_dict(qargs=measured_qubits)
    theoretical_probs = {
        str(k): float(v)
        for k, v in raw_theo.items()
        if float(v) > DEFAULT_ZERO_THRESHOLD
    }
    dm_copy = DensityMatrix(rotated_dm.data.copy(), dims=rotated_dm.dims())
    if seed is not None:
        dm_copy.seed(seed)
    raw_counts = dm_copy.sample_counts(shots=shots, qargs=measured_qubits)
    observed_counts = {str(k): int(v) for k, v in raw_counts.items()}
    return theoretical_probs, observed_counts, "Qiskit Noisy DensityMatrix.sample_counts"


def execute_experiment_config(raw_config: dict[str, Any]) -> dict[str, Any]:
    """Execute a validated isolated quantum experiment and return full state & measurement data."""
    config = validate_experiment_config(raw_config)
    preview = preview_experiment_circuit(config)
    init_qc, user_qc, _ = _build_experiment_circuits(config)

    num_qubits = config["num_qubits"]
    noise_cfg = config["noise"]
    noise_enabled = bool(noise_cfg["enabled"])

    init_sv = Statevector.from_instruction(init_qc)
    ideal_sv = init_sv.evolve(user_qc) if len(user_qc.data) > 0 else init_sv
    ideal_dm = DensityMatrix(ideal_sv)

    if noise_enabled:
        kraus_op = build_kraus_channel(noise_cfg["channel"], noise_cfg["probability"])
        noisy_dm = DensityMatrix(init_sv)
        if len(user_qc.data) > 0:
            for inst in user_qc.data:
                qargs = [user_qc.find_bit(q).index for q in inst.qubits]
                noisy_dm = noisy_dm.evolve(inst.operation, qargs=qargs)
                for q_idx in qargs:
                    noisy_dm = noisy_dm.evolve(kraus_op, qargs=[q_idx])
        else:
            for q_idx in range(num_qubits):
                noisy_dm = noisy_dm.evolve(kraus_op, qargs=[q_idx])
        final_dm = noisy_dm
    else:
        final_dm = ideal_dm

    include_zero = num_qubits <= 5
    if not noise_enabled:
        basis_states, sv_norm, purity = _serialize_statevector_basis(
            ideal_sv,
            num_qubits=num_qubits,
            include_zero_states=include_zero,
        )
        density_payload = None
        if num_qubits <= 4:
            mat = ideal_dm.data
            density_payload = {
                "dimension": int(mat.shape[0]),
                "trace": float(ideal_dm.trace().real),
                "purity": purity,
                "real_matrix": [[float(v.real) for v in row] for row in mat],
                "imag_matrix": [[float(v.imag) for v in row] for row in mat],
            }
        final_state = {
            "num_qubits": num_qubits,
            "total_basis_states": 1 << num_qubits,
            "non_zero_basis_states": sum(
                1 for b in basis_states if b["probability"] > DEFAULT_ZERO_THRESHOLD
            ),
            "bit_order": "MSB-first (leftmost bit = highest qubit index, rightmost bit = q0)",
            "state_type": "statevector",
            "is_pure": True,
            "purity": purity,
            "norm": sv_norm,
            "trace": float(ideal_dm.trace().real),
            "is_normalized": abs(sv_norm - 1.0) <= 1e-9,
            "basis_states": basis_states,
            "density_matrix": density_payload,
        }
    else:
        serialized_dm = _serialize_density_matrix(
            final_dm,
            num_qubits=num_qubits,
            include_zero_states=include_zero,
        )
        final_state = {
            "num_qubits": num_qubits,
            "total_basis_states": 1 << num_qubits,
            "non_zero_basis_states": sum(
                1
                for b in serialized_dm["basis_states"]
                if b["probability"] > DEFAULT_ZERO_THRESHOLD
            ),
            "bit_order": "MSB-first (leftmost bit = highest qubit index, rightmost bit = q0)",
            **serialized_dm,
        }

    # Per-qubit Bloch reduced states
    qubit_bloch_states: list[dict[str, Any]] = []
    for q_idx in range(num_qubits):
        traced_out = [i for i in range(num_qubits) if i != q_idx]
        reduced_q_dm = (
            partial_trace(final_dm, traced_out) if traced_out else final_dm
        )
        bloch_info = compute_bloch_from_density_matrix(reduced_q_dm)
        qubit_bloch_states.append(
            {
                "qubit_index": q_idx,
                "qubit_label": f"q{q_idx}",
                **bloch_info,
            }
        )

    # Measurement sampling
    theoretical_probs, observed_counts, sampler_backend = _sample_statevector_or_dm(
        ideal_sv=ideal_sv,
        final_dm=final_dm,
        user_qc=user_qc,
        init_qc=init_qc,
        config=config,
        noise_enabled=noise_enabled,
    )

    shots = config["shots"]
    measured_qubits = config["measured_qubits"]
    num_measured = len(measured_qubits)
    if num_measured <= 4:
        all_keys = [format(i, f"0{num_measured}b") for i in range(1 << num_measured)]
    else:
        all_keys = sorted(set(theoretical_probs.keys()) | set(observed_counts.keys()))

    full_theoretical: dict[str, float] = {}
    full_counts: dict[str, int] = {}
    full_frequencies: dict[str, float] = {}
    outcomes: list[dict[str, Any]] = []
    tvd_sum = 0.0
    max_abs_err = 0.0

    for key in all_keys:
        theo_p = float(theoretical_probs.get(key, 0.0))
        count = int(observed_counts.get(key, 0))
        freq = count / shots
        abs_err = abs(freq - theo_p)
        tvd_sum += abs_err
        if abs_err > max_abs_err:
            max_abs_err = abs_err

        full_theoretical[key] = theo_p
        full_counts[key] = count
        full_frequencies[key] = freq
        outcomes.append(
            {
                "binary": key,
                "ket": f"|{key}⟩",
                "theoretical_probability": theo_p,
                "observed_count": count,
                "observed_frequency": freq,
                "abs_difference": abs_err,
            }
        )

    noise_summary: dict[str, Any] | None = None
    if noise_enabled:
        channel_meta = NOISE_CHANNELS[noise_cfg["channel"]]
        ideal_purity = float(ideal_dm.purity().real)
        noisy_purity = float(final_dm.purity().real)
        fid = float(state_fidelity(ideal_dm, final_dm))
        noise_summary = {
            "channel": noise_cfg["channel"],
            "channel_name": channel_meta["name"],
            "probability": noise_cfg["probability"],
            "state_fidelity": fid,
            "ideal_purity": ideal_purity,
            "noisy_purity": noisy_purity,
            "purity_drop": max(0.0, ideal_purity - noisy_purity),
        }

    return {
        "isolated_from_games": True,
        "executed_at": _utc_now(),
        "config": copy.deepcopy(config),
        "circuit": preview,
        "final_state": final_state,
        "qubit_bloch_states": qubit_bloch_states,
        "measurement": {
            "sampler_backend": sampler_backend,
            "shots": shots,
            "basis": config["measurement_basis"],
            "basis_description": SUPPORTED_MEASUREMENT_BASES[config["measurement_basis"]],
            "measured_qubits": measured_qubits,
            "measured_qubit_labels": [f"q{i}" for i in measured_qubits],
            "theoretical_probabilities": full_theoretical,
            "observed_counts": full_counts,
            "observed_frequencies": full_frequencies,
            "outcomes": outcomes,
            "total_variation_distance": 0.5 * tvd_sum,
            "max_abs_error": max_abs_err,
        },
        "noise_summary": noise_summary,
        "_internal_final_dm": final_dm,
    }


def _strip_internal(result: dict[str, Any]) -> dict[str, Any]:
    """Return a clean copy of an execution result without internal Qiskit objects."""
    cleaned = {k: v for k, v in result.items() if not k.startswith("_")}
    return copy.deepcopy(cleaned)


@dataclass
class ExperimentRecord:
    """Saved quantum experiment with configuration, latest result, and run history."""

    experiment_id: str
    name: str
    description: str
    config: dict[str, Any]
    player_id: str = "default"
    latest_result: dict[str, Any] | None = None
    latest_dm: DensityMatrix | None = None
    run_history: list[dict[str, Any]] = field(default_factory=list)
    created_at: datetime = field(default_factory=_utc_now)
    updated_at: datetime = field(default_factory=_utc_now)

    def to_summary(self) -> dict[str, Any]:
        """Return lightweight experiment summary for history lists and comparison pickers."""
        latest = self.latest_result
        return {
            "experiment_id": self.experiment_id,
            "player_id": self.player_id,
            "name": self.name,
            "description": self.description,
            "num_qubits": self.config["num_qubits"],
            "gate_count": len(self.config["gate_sequence"]),
            "measurement_basis": self.config["measurement_basis"],
            "shots": self.config["shots"],
            "noise_enabled": bool(self.config["noise"]["enabled"]),
            "noise_channel": (
                self.config["noise"]["channel"] if self.config["noise"]["enabled"] else None
            ),
            "has_executed": latest is not None,
            "purity": latest["final_state"]["purity"] if latest else None,
            "is_pure": latest["final_state"]["is_pure"] if latest else None,
            "run_count": len(self.run_history),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    def to_detail(self) -> dict[str, Any]:
        """Return full reopenable experiment payload."""
        return {
            "experiment_id": self.experiment_id,
            "player_id": self.player_id,
            "name": self.name,
            "description": self.description,
            "isolated_from_games": True,
            "config": copy.deepcopy(self.config),
            "latest_result": copy.deepcopy(self.latest_result),
            "run_history": copy.deepcopy(self.run_history),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


def _parse_iso_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str) and value:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
    return _utc_now()


class ExperimentStudioService:
    """Thread-safe registry for isolated Quantum Experiment Studio sessions."""

    def __init__(self, analytics_service: Any | None = None) -> None:
        self._experiments: dict[str, ExperimentRecord] = {}
        self._lock = threading.RLock()
        self.analytics_service = analytics_service
        if self.analytics_service is not None:
            for item in self.analytics_service.load_all_experiments():
                latest_result = item.get("latest_result")
                rec = ExperimentRecord(
                    experiment_id=item["experiment_id"],
                    player_id=item.get("player_id", "default"),
                    name=item["name"],
                    description=item.get("description", ""),
                    config=item["config"],
                    latest_result=latest_result,
                    latest_dm=None,
                    run_history=item.get("run_history", []),
                    created_at=_parse_iso_datetime(item.get("created_at")),
                    updated_at=_parse_iso_datetime(item.get("updated_at")),
                )
                self._experiments[rec.experiment_id] = rec

    def _persist_record(self, record: ExperimentRecord) -> None:
        if self.analytics_service is None:
            return
        self.analytics_service.save_experiment_record(
            experiment_id=record.experiment_id,
            player_id=record.player_id,
            name=record.name,
            description=record.description,
            config=record.config,
            latest_result=record.latest_result,
            run_history=record.run_history,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )

    def get_metadata(self) -> dict[str, Any]:
        """Return supported gates, initial states, measurement bases, noise channels, and limits."""
        return {
            "min_qubits": MIN_QUBITS,
            "max_qubits": MAX_QUBITS,
            "max_gates": MAX_GATES,
            "min_shots": MIN_SHOTS,
            "max_shots": MAX_SHOTS,
            "arbitrary_code_execution_allowed": False,
            "gates": [
                {"id": gate_id, **info} for gate_id, info in SUPPORTED_GATES.items()
            ],
            "initial_states": [
                {"id": st_id, **info} for st_id, info in SUPPORTED_INITIAL_STATES.items()
            ],
            "measurement_bases": [
                {"id": b_id, "description": desc}
                for b_id, desc in SUPPORTED_MEASUREMENT_BASES.items()
            ],
            "noise_channels": [
                {"id": c_id, **info} for c_id, info in NOISE_CHANNELS.items()
            ],
        }

    def preview_circuit(self, raw_config: dict[str, Any]) -> dict[str, Any]:
        """Validate and preview a circuit configuration without saving or mutating games."""
        return preview_experiment_circuit(raw_config)

    def run_adhoc(self, raw_config: dict[str, Any]) -> dict[str, Any]:
        """Execute an ad-hoc circuit configuration without saving or mutating any game."""
        result = execute_experiment_config(raw_config)
        return _strip_internal(result)

    def create_experiment(
        self,
        name: str,
        description: str = "",
        raw_config: dict[str, Any] | None = None,
        execute: bool = True,
        experiment_id: str | None = None,
        player_id: str = "default",
    ) -> dict[str, Any]:
        """Create and save a new isolated quantum experiment (optionally executing immediately)."""
        clean_name = (name or "").strip()[:80]
        if not clean_name:
            raise ValueError("Experiment name must not be empty.")
        clean_desc = (description or "").strip()[:400]
        resolved_player = (player_id or "").strip() or "default"

        config = validate_experiment_config(raw_config or {})
        latest_clean: dict[str, Any] | None = None
        latest_dm: DensityMatrix | None = None
        run_history: list[dict[str, Any]] = []

        if execute:
            executed = execute_experiment_config(config)
            latest_dm = executed["_internal_final_dm"]
            latest_clean = _strip_internal(executed)
            run_history.append(
                {
                    "run_number": 1,
                    "executed_at": latest_clean["executed_at"],
                    "depth": latest_clean["circuit"]["total_depth"],
                    "gate_count": latest_clean["circuit"]["gate_count"],
                    "purity": latest_clean["final_state"]["purity"],
                    "is_pure": latest_clean["final_state"]["is_pure"],
                    "measurement_basis": config["measurement_basis"],
                    "shots": config["shots"],
                    "noise_enabled": config["noise"]["enabled"],
                    "top_outcome": max(
                        latest_clean["measurement"]["outcomes"],
                        key=lambda o: o["theoretical_probability"],
                    )["ket"]
                    if latest_clean["measurement"]["outcomes"]
                    else None,
                }
            )

        with self._lock:
            resolved_id = experiment_id or f"exp-{uuid4().hex[:10]}"
            if resolved_id in self._experiments:
                raise ValueError(f"Experiment '{resolved_id}' already exists.")
            record = ExperimentRecord(
                experiment_id=resolved_id,
                player_id=resolved_player,
                name=clean_name,
                description=clean_desc,
                config=config,
                latest_result=latest_clean,
                latest_dm=latest_dm,
                run_history=run_history,
            )
            self._experiments[resolved_id] = record
            self._persist_record(record)
            return record.to_detail()

    def _get_owned_record(
        self,
        experiment_id: str,
        player_id: str | None = None,
    ) -> ExperimentRecord:
        record = self._experiments.get(experiment_id)
        if record is None:
            raise ExperimentNotFoundError(f"Experiment '{experiment_id}' was not found.")
        if player_id is not None and record.player_id != player_id:
            raise ExperimentNotFoundError(
                f"Experiment '{experiment_id}' was not found for player '{player_id}'."
            )
        return record

    def list_experiments(self, player_id: str | None = None) -> list[dict[str, Any]]:
        """Return saved experiments ordered by most recently updated (filtered by player if provided)."""
        with self._lock:
            records = [
                r
                for r in self._experiments.values()
                if player_id is None or r.player_id == player_id
            ]
            records.sort(key=lambda r: r.updated_at, reverse=True)
            return [r.to_summary() for r in records]

    def get_experiment(
        self,
        experiment_id: str,
        player_id: str | None = None,
    ) -> dict[str, Any]:
        """Reopen a saved experiment by ID."""
        with self._lock:
            record = self._get_owned_record(experiment_id, player_id)
            return record.to_detail()

    def update_experiment(
        self,
        experiment_id: str,
        name: str | None = None,
        description: str | None = None,
        raw_config: dict[str, Any] | None = None,
        execute: bool = False,
        player_id: str | None = None,
    ) -> dict[str, Any]:
        """Update a saved experiment's metadata and/or configuration."""
        with self._lock:
            record = self._get_owned_record(experiment_id, player_id)

            if name is not None:
                clean_name = name.strip()[:80]
                if not clean_name:
                    raise ValueError("Experiment name must not be empty.")
                record.name = clean_name
            if description is not None:
                record.description = description.strip()[:400]
            if raw_config is not None:
                record.config = validate_experiment_config(raw_config)

            record.updated_at = _utc_now()
            self._persist_record(record)

        if execute:
            return self.execute_saved_experiment(experiment_id, player_id=player_id)

        with self._lock:
            return self._experiments[experiment_id].to_detail()

    def execute_saved_experiment(
        self,
        experiment_id: str,
        override_config: dict[str, Any] | None = None,
        player_id: str | None = None,
    ) -> dict[str, Any]:
        """Execute a saved experiment (optionally with updated config) and append to run history."""
        with self._lock:
            record = self._get_owned_record(experiment_id, player_id)
            target_config = (
                validate_experiment_config(override_config)
                if override_config is not None
                else copy.deepcopy(record.config)
            )

        executed = execute_experiment_config(target_config)
        latest_dm = executed["_internal_final_dm"]
        latest_clean = _strip_internal(executed)

        with self._lock:
            record = self._get_owned_record(experiment_id, player_id)
            record.config = target_config
            record.latest_dm = latest_dm
            record.latest_result = latest_clean
            record.updated_at = _utc_now()
            run_num = len(record.run_history) + 1
            record.run_history.append(
                {
                    "run_number": run_num,
                    "executed_at": latest_clean["executed_at"],
                    "depth": latest_clean["circuit"]["total_depth"],
                    "gate_count": latest_clean["circuit"]["gate_count"],
                    "purity": latest_clean["final_state"]["purity"],
                    "is_pure": latest_clean["final_state"]["is_pure"],
                    "measurement_basis": target_config["measurement_basis"],
                    "shots": target_config["shots"],
                    "noise_enabled": target_config["noise"]["enabled"],
                    "top_outcome": max(
                        latest_clean["measurement"]["outcomes"],
                        key=lambda o: o["theoretical_probability"],
                    )["ket"]
                    if latest_clean["measurement"]["outcomes"]
                    else None,
                }
            )
            self._persist_record(record)
            return record.to_detail()

    def compare_experiments(
        self,
        experiment_ids: list[str],
        player_id: str | None = None,
    ) -> dict[str, Any]:
        """Compare 2 or more saved experiments side-by-side (auto-executing any unrun ones)."""
        unique_ids: list[str] = []
        for eid in experiment_ids:
            if eid not in unique_ids:
                unique_ids.append(eid)

        if len(unique_ids) < 2:
            raise ValueError("Select at least 2 distinct experiments to compare.")

        records: list[ExperimentRecord] = []
        for eid in unique_ids:
            with self._lock:
                rec = self._get_owned_record(eid, player_id)
                needs_run = rec.latest_result is None
                needs_dm = rec.latest_result is not None and rec.latest_dm is None
                cfg_copy = copy.deepcopy(rec.config) if needs_dm else None
            if needs_run:
                self.execute_saved_experiment(eid, player_id=player_id)
            elif needs_dm and cfg_copy is not None:
                re_exec = execute_experiment_config(cfg_copy)
                with self._lock:
                    self._experiments[eid].latest_dm = re_exec["_internal_final_dm"]
            with self._lock:
                records.append(self._experiments[eid])

        items: list[dict[str, Any]] = []
        all_outcome_keys: set[str] = set()
        for rec in records:
            assert rec.latest_result is not None
            res = rec.latest_result
            theo = res["measurement"]["theoretical_probabilities"]
            all_outcome_keys.update(theo.keys())
            items.append(
                {
                    "experiment_id": rec.experiment_id,
                    "name": rec.name,
                    "num_qubits": rec.config["num_qubits"],
                    "initial_states": list(rec.config["initial_states"]),
                    "gate_count": res["circuit"]["gate_count"],
                    "depth": res["circuit"]["total_depth"],
                    "measurement_basis": rec.config["measurement_basis"],
                    "shots": rec.config["shots"],
                    "noise_enabled": rec.config["noise"]["enabled"],
                    "noise_channel": (
                        rec.config["noise"]["channel"] if rec.config["noise"]["enabled"] else None
                    ),
                    "noise_probability": (
                        rec.config["noise"]["probability"]
                        if rec.config["noise"]["enabled"]
                        else None
                    ),
                    "is_pure": res["final_state"]["is_pure"],
                    "purity": res["final_state"]["purity"],
                    "theoretical_probabilities": copy.deepcopy(theo),
                    "observed_frequencies": copy.deepcopy(
                        res["measurement"]["observed_frequencies"]
                    ),
                }
            )

        sorted_outcomes = sorted(all_outcome_keys)
        pairwise_comparisons: list[dict[str, Any]] = []
        for i in range(len(records)):
            for j in range(i + 1, len(records)):
                rec_a = records[i]
                rec_b = records[j]
                assert rec_a.latest_dm is not None and rec_b.latest_dm is not None
                assert rec_a.latest_result is not None and rec_b.latest_result is not None

                same_dim = rec_a.config["num_qubits"] == rec_b.config["num_qubits"]
                fid = (
                    float(state_fidelity(rec_a.latest_dm, rec_b.latest_dm))
                    if same_dim
                    else None
                )

                probs_a = rec_a.latest_result["measurement"]["theoretical_probabilities"]
                probs_b = rec_b.latest_result["measurement"]["theoretical_probabilities"]
                tvd = 0.5 * sum(
                    abs(float(probs_a.get(k, 0.0)) - float(probs_b.get(k, 0.0)))
                    for k in set(probs_a.keys()) | set(probs_b.keys())
                )
                pairwise_comparisons.append(
                    {
                        "experiment_a_id": rec_a.experiment_id,
                        "experiment_a_name": rec_a.name,
                        "experiment_b_id": rec_b.experiment_id,
                        "experiment_b_name": rec_b.name,
                        "same_qubit_count": same_dim,
                        "state_fidelity": fid,
                        "total_variation_distance": float(tvd),
                        "purity_difference": float(
                            rec_b.latest_result["final_state"]["purity"]
                            - rec_a.latest_result["final_state"]["purity"]
                        ),
                    }
                )

        return {
            "count": len(items),
            "outcome_keys": sorted_outcomes,
            "experiments": items,
            "pairwise": pairwise_comparisons,
        }

    def delete_experiment(
        self,
        experiment_id: str,
        player_id: str | None = None,
    ) -> None:
        """Delete a saved experiment by ID."""
        with self._lock:
            self._get_owned_record(experiment_id, player_id)
            del self._experiments[experiment_id]
            if self.analytics_service is not None:
                self.analytics_service.delete_experiment_record(experiment_id)
