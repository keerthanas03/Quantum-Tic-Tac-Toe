"""Qiskit quantum circuit operations and probability simulation isolated from game state."""

from __future__ import annotations

from typing import Any, Callable

from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister
from qiskit.primitives import StatevectorSampler
from qiskit.quantum_info import Statevector

from state_inspector import (
    DEFAULT_ZERO_THRESHOLD,
    MAX_REDUCED_SUBSET_QUBITS,
    _get_qubit_labels,
    _simulate_pure_or_projected_statevector,
    parse_qubit_selection,
)

SUPPORTED_MEASUREMENT_BASES: dict[str, str] = {
    "Z": "Computational basis {|0⟩, |1⟩} (direct Z-axis measurement).",
    "X": "Hadamard basis {|+⟩, |−⟩} (applies H before measurement).",
    "Y": "Circular basis {|+i⟩, |−i⟩} (applies S† then H before measurement).",
}


class QuantumCircuitService:
    """Encapsulates Qiskit QuantumCircuit construction, collapse sampling, and experiments."""

    def __init__(self, num_cells: int = 9, max_moves: int = 9) -> None:
        self.num_cells = num_cells
        self.max_moves = max_moves
        self.reset()

    def reset(self) -> None:
        """Create fresh quantum and classical registers for a new circuit."""
        self.q = QuantumRegister(self.num_cells, "q")
        self.m = QuantumRegister(self.max_moves, "m")
        self.c = ClassicalRegister(self.num_cells, "c")
        self.qc = QuantumCircuit(self.q, self.m, self.c)

    def apply_superposition_move(
        self,
        cell_a: int,
        cell_b: int,
        ancilla_idx: int,
        on_gate: Callable[[str, list[int]], None] | None = None,
    ) -> None:
        """Entangle ancilla qubit m[ancilla_idx] across cell_a and cell_b."""
        if not (0 <= ancilla_idx < self.max_moves):
            raise ValueError(f"Ancilla index {ancilla_idx} out of bounds (0-{self.max_moves - 1}).")

        ancilla_idx_global = self.num_cells + ancilla_idx
        ancilla_qubit = self.m[ancilla_idx]

        self.qc.h(ancilla_qubit)
        if on_gate is not None:
            on_gate("H", [ancilla_idx_global])

        self.qc.cx(ancilla_qubit, self.q[cell_a])
        if on_gate is not None:
            on_gate("CX", [ancilla_idx_global, cell_a])

        self.qc.x(ancilla_qubit)
        if on_gate is not None:
            on_gate("X", [ancilla_idx_global])

        self.qc.cx(ancilla_qubit, self.q[cell_b])
        if on_gate is not None:
            on_gate("CX", [ancilla_idx_global, cell_b])

        self.qc.x(ancilla_qubit)
        if on_gate is not None:
            on_gate("X", [ancilla_idx_global])

    def measure_and_sample(self, nodes: list[int], shots: int = 1) -> tuple[str, dict[int, int]]:
        """Execute a single game collapse measurement (mutates self.qc with measure gates)."""
        for node in nodes:
            self.qc.measure(self.q[node], self.c[node])

        sampler = StatevectorSampler()
        result = sampler.run([self.qc], shots=shots).result()
        bitstring: str = result[0].data.c.get_bitstrings()[0]

        # Qiskit bitstrings are big-endian (c[8]..c[0]), so cell i maps to index (num_cells - 1 - i).
        measured_bits = {
            node: int(bitstring[self.num_cells - 1 - node])
            for node in nodes
        }
        return bitstring, measured_bits

    def simulate_measurement_experiment(
        self,
        qubits: list[int] | str | None = None,
        shots: int = 1000,
        basis: str = "Z",
        recorded_bitstring: str | None = None,
    ) -> dict[str, Any]:
        """Run a non-mutating repeated-shot probability experiment on a copy of self.qc."""
        if not (1 <= shots <= 100_000):
            raise ValueError("shots must be between 1 and 100,000.")

        basis_upper = basis.strip().upper()
        if basis_upper not in SUPPORTED_MEASUREMENT_BASES:
            raise ValueError(
                f"Unsupported measurement basis '{basis}'. Supported: Z, X, Y."
            )

        parsed_qubits = parse_qubit_selection(qubits, self.qc.num_qubits)
        if parsed_qubits is None:
            touched: set[int] = set()
            for inst in self.qc.data:
                if inst.operation.name == "barrier":
                    continue
                for q in inst.qubits:
                    touched.add(self.qc.find_bit(q).index)
            cell_touched = sorted(idx for idx in touched if idx < self.num_cells)
            if cell_touched:
                target_qubits = cell_touched[:MAX_REDUCED_SUBSET_QUBITS]
            else:
                target_qubits = [0, 1]
        else:
            if len(parsed_qubits) > MAX_REDUCED_SUBSET_QUBITS:
                raise ValueError(
                    f"Measurement simulator supports 1 to {MAX_REDUCED_SUBSET_QUBITS} qubits."
                )
            target_qubits = parsed_qubits

        has_measure = any(inst.operation.name == "measure" for inst in self.qc.data)

        basis_qc = QuantumCircuit(self.qc.num_qubits)
        if basis_upper == "X":
            for q_idx in target_qubits:
                basis_qc.h(q_idx)
        elif basis_upper == "Y":
            for q_idx in target_qubits:
                basis_qc.sdg(q_idx)
                basis_qc.h(q_idx)

        base_sv = _simulate_pure_or_projected_statevector(
            self.qc,
            recorded_bitstring=recorded_bitstring,
        )
        rotated_sv = base_sv.evolve(basis_qc) if len(basis_qc.data) > 0 else base_sv

        raw_theo = rotated_sv.probabilities_dict(qargs=target_qubits)
        theoretical_probs: dict[str, float] = {
            str(k): float(v)
            for k, v in raw_theo.items()
            if float(v) > DEFAULT_ZERO_THRESHOLD
        }

        if not has_measure:
            sim_qc = self.qc.copy()
            if basis_upper == "X":
                for q_idx in target_qubits:
                    sim_qc.h(q_idx)
            elif basis_upper == "Y":
                for q_idx in target_qubits:
                    sim_qc.sdg(q_idx)
                    sim_qc.h(q_idx)
            exp_reg = ClassicalRegister(len(target_qubits), "exp")
            sim_qc.add_register(exp_reg)
            sim_qc.measure(target_qubits, exp_reg)

            sampler = StatevectorSampler()
            result = sampler.run([sim_qc], shots=shots).result()
            raw_counts = result[0].data.exp.get_counts()
            sampler_backend = "Qiskit StatevectorSampler"
        else:
            raw_counts = rotated_sv.sample_counts(shots=shots, qargs=target_qubits)
            sampler_backend = "Qiskit Projected Statevector.sample_counts"

        observed_counts: dict[str, int] = {str(k): int(v) for k, v in raw_counts.items()}

        num_measured = len(target_qubits)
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

        return {
            "experiment_type": "independent_repeated_shots",
            "session_mutated": False,
            "sampler_backend": sampler_backend,
            "shots": shots,
            "basis": basis_upper,
            "basis_description": SUPPORTED_MEASUREMENT_BASES[basis_upper],
            "measured_qubits": target_qubits,
            "measured_qubit_labels": _get_qubit_labels(self.qc, target_qubits),
            "bit_order": "MSB-first (leftmost bit = highest measured qubit index, rightmost bit = lowest)",
            "theoretical_probabilities": full_theoretical,
            "observed_counts": full_counts,
            "observed_frequencies": full_frequencies,
            "outcomes": outcomes,
            "total_variation_distance": 0.5 * tvd_sum,
            "max_abs_error": max_abs_err,
        }

    def get_diagram(self) -> str:
        """Return an ASCII/Unicode text diagram of the current circuit."""
        return str(self.qc.draw(output="text"))

    def get_metadata(self) -> dict[str, Any]:
        """Return circuit diagram and structural metadata."""
        return {
            "circuit": self.get_diagram(),
            "num_qubits": self.qc.num_qubits,
            "num_clbits": self.qc.num_clbits,
            "depth": self.qc.depth(),
        }
