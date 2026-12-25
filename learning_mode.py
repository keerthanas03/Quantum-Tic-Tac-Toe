"""Guided beginner Quantum Learning Mode backed by the live Qiskit simulation engine."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
import threading
from typing import Any

from experiment_studio import execute_experiment_config

LEARNING_LESSONS: tuple[dict[str, Any], ...] = (
    {
        "lesson_id": "intro-qubits",
        "order": 1,
        "title": "Introduction to Qubits",
        "subtitle": "Meet the fundamental unit of quantum information.",
        "key_terms": [
            {"term": "Qubit", "meaning": "A quantum bit that can exist in |0⟩, |1⟩, or a blend of both."},
            {"term": "Ket |ψ⟩", "meaning": "Dirac notation used to label a quantum state."},
            {"term": "Bloch Sphere", "meaning": "A 3D globe showing a single qubit's exact orientation."},
        ],
        "short_explanation": (
            "A qubit is the quantum version of a computer bit. While a standard bit is locked at 0 or 1, "
            "a qubit can point anywhere on a 3D globe called the Bloch sphere—including |0⟩ (North Pole), "
            "|1⟩ (South Pole), or halfway points like |+⟩ on the equator."
        ),
        "practical_example": (
            "In Quantum Tic-Tac-Toe, each of the 9 board squares is paired with its own cell qubit (q₀–q₈). "
            "Before any move touches a square, its qubit starts safely in the ground state |0⟩."
        ),
        "hint": (
            "Try switching between |0⟩, |1⟩ (X gate), and |+⟩ (H gate). Watch how ⟨Z⟩ flips from +1.0 to −1.0 "
            "for |1⟩, and moves to ⟨X⟩ = +1.0 on the equator for |+⟩!"
        ),
        "experiment_prompt": "Test different single-qubit states and watch the Qiskit Bloch coordinates & probabilities update.",
        "experiment_options": [
            {
                "id": "ground_zero",
                "label": "Ground State |0⟩",
                "takeaway": "|0⟩ sits at the North Pole (⟨Z⟩ = +1.0) and always measures 0.",
                "config": {
                    "num_qubits": 1,
                    "initial_states": ["0"],
                    "gate_sequence": [],
                    "measurement_basis": "Z",
                    "shots": 200,
                    "seed": 42,
                },
            },
            {
                "id": "excited_one",
                "label": "Flip to |1⟩ (X Gate)",
                "takeaway": "Applying X flips |0⟩ to |1⟩ at the South Pole (⟨Z⟩ = −1.0), measuring 1 every time.",
                "config": {
                    "num_qubits": 1,
                    "initial_states": ["0"],
                    "gate_sequence": [{"gate": "X", "target": 0, "control": None}],
                    "measurement_basis": "Z",
                    "shots": 200,
                    "seed": 42,
                },
            },
            {
                "id": "equator_plus",
                "label": "Equator |+⟩ (H Gate)",
                "takeaway": "H places the qubit on the equator (⟨X⟩ = +1.0, ⟨Z⟩ = 0.0) with 50/50 probabilities.",
                "config": {
                    "num_qubits": 1,
                    "initial_states": ["0"],
                    "gate_sequence": [{"gate": "H", "target": 0, "control": None}],
                    "measurement_basis": "Z",
                    "shots": 200,
                    "seed": 42,
                },
            },
        ],
        "quiz": {
            "question": "Where does the state |1⟩ sit on the Bloch sphere, and what is its Z expectation value ⟨Z⟩?",
            "options": [
                "North Pole, with ⟨Z⟩ = +1",
                "South Pole, with ⟨Z⟩ = −1",
                "Equator, with ⟨Z⟩ = 0",
                "Center of the sphere, with Purity = 0.5",
            ],
            "correct_index": 1,
            "hint": "Run the 'Flip to |1⟩ (X Gate)' option above and check the ⟨Z⟩ coordinate.",
            "explanation": (
                "The North Pole corresponds to |0⟩ (⟨Z⟩ = +1), while the South Pole corresponds to |1⟩ (⟨Z⟩ = −1). "
                "The equator holds equal superpositions like |+⟩ and |−⟩ where ⟨Z⟩ = 0."
            ),
        },
    },
    {
        "lesson_id": "classical-vs-qubit",
        "order": 2,
        "title": "Classical Bit vs Qubit",
        "subtitle": "See why phase makes qubits fundamentally richer than ordinary bits.",
        "key_terms": [
            {"term": "Classical Bit", "meaning": "Strictly 0 or 1 with no phase or superposition."},
            {"term": "Quantum Phase", "meaning": "The + or − sign (or angle) between |0⟩ and |1⟩ amplitudes."},
            {"term": "Basis", "meaning": "The direction (Z, X, or Y) along which you ask a qubit a yes/no question."},
        ],
        "short_explanation": (
            "A classical bit has only two possible states: 0 or 1. A qubit not only blends |0⟩ and |1⟩, "
            "it also carries quantum phase—so |+⟩ = (|0⟩ + |1⟩)/√2 and |−⟩ = (|0⟩ − |1⟩)/√2 look identical in "
            "the Z basis (50/50) yet point in opposite directions in the X basis!"
        ),
        "practical_example": (
            "Classical Tic-Tac-Toe only needs deterministic squares (empty, X, or O). Quantum Tic-Tac-Toe uses "
            "quantum amplitudes and phases across qubits so multiple branches interfere before measurement."
        ),
        "hint": (
            "Compare |+⟩ vs |−⟩ in Z-basis (both 50/50) and then switch to the X-basis option! "
            "Notice how |−⟩ measures 100% |1⟩ in the X-basis because its phase is inverted."
        ),
        "experiment_prompt": "Compare deterministic bits against quantum phase states |+⟩ and |−⟩ across Z and X bases.",
        "experiment_options": [
            {
                "id": "classical_like",
                "label": "Classical-like |1⟩ (Z-basis)",
                "takeaway": "Like a classical bit set to 1, |1⟩ produces 100% |1⟩ in the Z basis.",
                "config": {
                    "num_qubits": 1,
                    "initial_states": ["1"],
                    "gate_sequence": [],
                    "measurement_basis": "Z",
                    "shots": 200,
                    "seed": 42,
                },
            },
            {
                "id": "minus_z_basis",
                "label": "Phase State |−⟩ in Z-basis",
                "takeaway": "In Z-basis, |−⟩ gives 50% |0⟩ and 50% |1⟩—the − sign is hidden in Im/Re amplitude!",
                "config": {
                    "num_qubits": 1,
                    "initial_states": ["-"],
                    "gate_sequence": [],
                    "measurement_basis": "Z",
                    "shots": 200,
                    "seed": 42,
                },
            },
            {
                "id": "minus_x_basis",
                "label": "Phase State |−⟩ in X-basis",
                "takeaway": "In X-basis, |−⟩ yields 100% |1⟩ (while |+⟩ yields 100% |0⟩), proving phase is physically real!",
                "config": {
                    "num_qubits": 1,
                    "initial_states": ["-"],
                    "gate_sequence": [],
                    "measurement_basis": "X",
                    "shots": 200,
                    "seed": 42,
                },
            },
        ],
        "quiz": {
            "question": "How do |+⟩ and |−⟩ differ, even though both give 50% |0⟩ and 50% |1⟩ in the Z basis?",
            "options": [
                "|+⟩ is a classical bit, while |−⟩ is noisy",
                "They differ by quantum phase (relative + vs − sign), visible in the X basis",
                "|−⟩ always collapses to 0 in every basis",
                "There is no physical difference between |+⟩ and |−⟩",
            ],
            "correct_index": 1,
            "hint": "Check the 'Phase State |−⟩ in X-basis' experiment result and Re(α) sign.",
            "explanation": (
                "The relative phase between |0⟩ and |1⟩ distinguishes |+⟩ (Re = +0.707) from |−⟩ (Re = −0.707). "
                "Measuring in the X basis rotates that phase difference into a 100% distinguishable outcome."
            ),
        },
    },
    {
        "lesson_id": "superposition",
        "order": 3,
        "title": "Superposition",
        "subtitle": "Being in multiple computational states at once with wave-like amplitudes.",
        "key_terms": [
            {"term": "Superposition", "meaning": "A valid quantum combination α|0⟩ + β|1⟩ before measurement."},
            {"term": "Amplitude (α)", "meaning": "Complex weight whose squared magnitude |α|² equals outcome probability."},
            {"term": "Born Rule", "meaning": "Probability of measuring state |k⟩ equals |αₖ|²."},
        ],
        "short_explanation": (
            "Superposition means a qubit's state is a linear combination of basis states, written as "
            "α|0⟩ + β|1⟩. When you have 2 qubits in superposition, 4 states (|00⟩, |01⟩, |10⟩, |11⟩) can all "
            "have non-zero probability simultaneously!"
        ),
        "practical_example": (
            "Every Quantum Tic-Tac-Toe move places your spooky mark (like X₁) in a 50/50 superposition "
            "between two chosen board cells—representing |cell A = 1, cell B = 0⟩ + |cell A = 0, cell B = 1⟩."
        ),
        "hint": (
            "Run '2-Qubit Equal Superposition' to see all 4 states at 25% each, then try 'Phase-Shifted T Gate' "
            "to see that T changes the complex phase without changing the 50/50 Z-probabilities."
        ),
        "experiment_prompt": "Create 1-qubit and 2-qubit superpositions and inspect their amplitudes & probabilities.",
        "experiment_options": [
            {
                "id": "one_qubit_super",
                "label": "1-Qubit Superposition (H)",
                "takeaway": "One H gate creates 2 active states (|0⟩ and |1⟩), each with amplitude 0.7071 (50%).",
                "config": {
                    "num_qubits": 1,
                    "initial_states": ["0"],
                    "gate_sequence": [{"gate": "H", "target": 0, "control": None}],
                    "measurement_basis": "Z",
                    "shots": 400,
                    "seed": 42,
                },
            },
            {
                "id": "two_qubit_super",
                "label": "2-Qubit Uniform (H on q₀, q₁)",
                "takeaway": "Two H gates create 2² = 4 equal states (|00⟩, |01⟩, |10⟩, |11⟩) at 25% each!",
                "config": {
                    "num_qubits": 2,
                    "initial_states": ["0", "0"],
                    "gate_sequence": [
                        {"gate": "H", "target": 0, "control": None},
                        {"gate": "H", "target": 1, "control": None},
                    ],
                    "measurement_basis": "Z",
                    "shots": 400,
                    "seed": 42,
                },
            },
            {
                "id": "phase_t_super",
                "label": "Complex Amplitude (H then T)",
                "takeaway": "T rotates |1⟩'s phase by π/4 (Re = 0.5, Im = 0.5), keeping |α|² = 50%!",
                "config": {
                    "num_qubits": 1,
                    "initial_states": ["0"],
                    "gate_sequence": [
                        {"gate": "H", "target": 0, "control": None},
                        {"gate": "T", "target": 0, "control": None},
                    ],
                    "measurement_basis": "Z",
                    "shots": 400,
                    "seed": 42,
                },
            },
        ],
        "quiz": {
            "question": "If a qubit has amplitude α₀ = 1/√2 on |0⟩, what is the probability of measuring |0⟩?",
            "options": [
                "1/√2 (≈ 70.7%)",
                "|1/√2|² = 1/2 (50%)",
                "100%",
                "0%",
            ],
            "correct_index": 1,
            "hint": "Remember the Born rule: probability equals the squared magnitude of the amplitude.",
            "explanation": (
                "By the Born rule, P(|0⟩) = |α₀|² = (1/√2)² = 1/2 = 50%. Notice amplitudes are square roots "
                "of probabilities so they can interfere positively or negatively."
            ),
        },
    },
    {
        "lesson_id": "hadamard-gate",
        "order": 4,
        "title": "Hadamard Gate",
        "subtitle": "The gateway to superposition and quantum interference.",
        "key_terms": [
            {"term": "Hadamard (H)", "meaning": "Single-qubit gate mapping |0⟩ → |+⟩ and |1⟩ → |−⟩."},
            {"term": "Reversible", "meaning": "Every unitary gate can be undone; H followed by H returns |0⟩."},
            {"term": "Interference", "meaning": "Amplitudes adding up or canceling out before measurement."},
        ],
        "short_explanation": (
            "The Hadamard gate (H) is the most famous gate in quantum computing. Applied once to |0⟩, it creates "
            "a 50/50 superposition. Applied twice (H → H), the two branches interfere and cancel |1⟩ completely, "
            "returning 100% |0⟩—something two random coin flips could never do!"
        ),
        "practical_example": (
            "In Quantum Tic-Tac-Toe, every move applies an H gate to a fresh move ancilla qubit mᵢ so your mark "
            "splits cleanly across two squares at 50/50."
        ),
        "hint": (
            "Compare 'Single H' (random 50/50) vs 'Double H (H → H)' (100% |0⟩). Then try 'H → Z → H' to watch "
            "phase interference flip the output to 100% |1⟩!"
        ),
        "experiment_prompt": "Test 1 Hadamard vs 2 Hadamards vs H-Z-H interference on Qiskit.",
        "experiment_options": [
            {
                "id": "single_h",
                "label": "Single H Gate",
                "takeaway": "One H gate splits |0⟩ into 50% |0⟩ and 50% |1⟩.",
                "config": {
                    "num_qubits": 1,
                    "initial_states": ["0"],
                    "gate_sequence": [{"gate": "H", "target": 0, "control": None}],
                    "measurement_basis": "Z",
                    "shots": 400,
                    "seed": 42,
                },
            },
            {
                "id": "double_h",
                "label": "Double H (H → H)",
                "takeaway": "Two H gates interfere destructively on |1⟩ and return 100% |0⟩!",
                "config": {
                    "num_qubits": 1,
                    "initial_states": ["0"],
                    "gate_sequence": [
                        {"gate": "H", "target": 0, "control": None},
                        {"gate": "H", "target": 0, "control": None},
                    ],
                    "measurement_basis": "Z",
                    "shots": 400,
                    "seed": 42,
                },
            },
            {
                "id": "h_z_h",
                "label": "Interference (H → Z → H)",
                "takeaway": "Flipping phase with Z in the middle reverses interference: H·Z·H|0⟩ = |1⟩ (100%)!",
                "config": {
                    "num_qubits": 1,
                    "initial_states": ["0"],
                    "gate_sequence": [
                        {"gate": "H", "target": 0, "control": None},
                        {"gate": "Z", "target": 0, "control": None},
                        {"gate": "H", "target": 0, "control": None},
                    ],
                    "measurement_basis": "Z",
                    "shots": 400,
                    "seed": 42,
                },
            },
        ],
        "quiz": {
            "question": "If you start in |0⟩ and apply two Hadamard gates in a row (H → H), what is the final state?",
            "options": [
                "50% |0⟩ and 50% |1⟩, just like flipping two coins",
                "100% |0⟩, because H is its own inverse and amplitudes interfere",
                "100% |1⟩",
                "A maximally mixed state",
            ],
            "correct_index": 1,
            "hint": "Run 'Double H (H → H)' in the experiment above and look at the probability histogram.",
            "explanation": (
                "Unlike random classical coin flips, Hadamard gates are unitary and reversible (H² = I). "
                "The second H causes constructive interference on |0⟩ and destructive interference on |1⟩."
            ),
        },
    },
    {
        "lesson_id": "quantum-entanglement",
        "order": 5,
        "title": "Quantum Entanglement",
        "subtitle": "Correlated qubits whose fates are inseparable.",
        "key_terms": [
            {"term": "Entanglement", "meaning": "A shared quantum state that cannot be factored into separate single-qubit states."},
            {"term": "Bell State", "meaning": "Maximally entangled 2-qubit state (|00⟩ + |11⟩)/√2."},
            {"term": "Reduced Purity", "meaning": "Purity drops below 1.0 when inspecting just one half of an entangled pair."},
        ],
        "short_explanation": (
            "When two qubits are entangled in a Bell state (|00⟩ + |11⟩)/√2, neither qubit has a definite "
            "value on its own—yet measuring q₀ immediately guarantees q₁ will match! Notice each individual "
            "qubit's reduced Bloch purity drops to 0.500 (maximally mixed) even though the whole 2-qubit system is pure (1.000)."
        ),
        "practical_example": (
            "In Quantum Tic-Tac-Toe, overlapping spooky moves entangle board squares. Looking at one square alone "
            "gives purity < 1, and collapsing one cell cascades through its entangled partners."
        ),
        "hint": (
            "Compare 'Unentangled (H on both)' (all 4 outcomes 25%) against 'Bell Pair (H + CX)' (only |00⟩ and |11⟩ at 50% each, "
            "with single-qubit Bloch purity = 0.500!)."
        ),
        "experiment_prompt": "Compare independent superpositions against an entangled Bell pair on Qiskit.",
        "experiment_options": [
            {
                "id": "unentangled",
                "label": "Unentangled (H on q₀ & q₁)",
                "takeaway": "No entanglement: q₀ and q₁ are independent, so |01⟩ and |10⟩ appear 50% of the time and each qubit's purity is 1.000.",
                "config": {
                    "num_qubits": 2,
                    "initial_states": ["0", "0"],
                    "gate_sequence": [
                        {"gate": "H", "target": 0, "control": None},
                        {"gate": "H", "target": 1, "control": None},
                    ],
                    "measurement_basis": "Z",
                    "shots": 500,
                    "seed": 42,
                },
            },
            {
                "id": "bell_phi_plus",
                "label": "Bell State |Φ+⟩ (H + CX)",
                "takeaway": "Entangled! Only |00⟩ and |11⟩ occur (50% each). Global purity is 1.000, while each qubit's local purity drops to 0.500.",
                "config": {
                    "num_qubits": 2,
                    "initial_states": ["0", "0"],
                    "gate_sequence": [
                        {"gate": "H", "target": 0, "control": None},
                        {"gate": "CX", "target": 1, "control": 0},
                    ],
                    "measurement_basis": "Z",
                    "shots": 500,
                    "seed": 42,
                },
            },
            {
                "id": "bell_psi_plus",
                "label": "Anti-Correlated |Ψ+⟩",
                "takeaway": "Initializing q₁ to |1⟩ creates (|01⟩ + |10⟩)/√2—measuring one qubit guarantees the opposite bit on the other!",
                "config": {
                    "num_qubits": 2,
                    "initial_states": ["0", "1"],
                    "gate_sequence": [
                        {"gate": "H", "target": 0, "control": None},
                        {"gate": "CX", "target": 1, "control": 0},
                    ],
                    "measurement_basis": "Z",
                    "shots": 500,
                    "seed": 42,
                },
            },
        ],
        "quiz": {
            "question": "In the Bell state (|00⟩ + |11⟩)/√2, if you measure q₀ and get 1, what will q₁ be?",
            "options": [
                "Randomly 0 or 1 with 50% chance each",
                "Definitely 1 (100% correlated)",
                "Definitely 0",
                "It stays uncollapsed until another H gate runs",
            ],
            "correct_index": 1,
            "hint": "Check which basis states have non-zero probability in 'Bell State |Φ+⟩ (H + CX)'.",
            "explanation": (
                "Only |00⟩ and |11⟩ exist in (|00⟩ + |11⟩)/√2. Observing q₀ = 1 projects the entire 2-qubit state "
                "onto |11⟩, so q₁ is guaranteed to be 1."
            ),
        },
    },
    {
        "lesson_id": "cnot-gate",
        "order": 6,
        "title": "CNOT Gate",
        "subtitle": "Controlled-NOT: the fundamental two-qubit entangling gate.",
        "key_terms": [
            {"term": "Control Qubit", "meaning": "The qubit that decides whether the target gets flipped."},
            {"term": "Target Qubit", "meaning": "The qubit that flips (X) whenever the control is |1⟩."},
            {"term": "CX Gate", "meaning": "Two-qubit Controlled-NOT gate used to link qubits together."},
        ],
        "short_explanation": (
            "The Controlled-NOT (CX) gate inspects a control qubit and flips a target qubit if and only if "
            "the control is |1⟩. When the control is in a superposition |+⟩, CX flips the target in only half "
            "of the quantum branch—turning two separate qubits into an entangled state!"
        ),
        "practical_example": (
            "Quantum Tic-Tac-Toe uses two CX gates per move—CX(mᵢ, qₐ) and CX(mᵢ, q_b)—so your move ancilla "
            "activates either Cell A or Cell B depending on whether mᵢ is |1⟩ or |0⟩."
        ),
        "hint": (
            "Test CX with control q₀ = |0⟩ (target unchanged), control q₀ = |1⟩ (target flipped), and control "
            "q₀ = |+⟩ (entangles q₀ and q₁ into |00⟩ + |11⟩!)."
        ),
        "experiment_prompt": "Test how CX(q₀ → q₁) behaves on |00⟩, |10⟩, and |+0⟩.",
        "experiment_options": [
            {
                "id": "ctrl_zero",
                "label": "Control q₀ = |0⟩, Target q₁ = |0⟩",
                "takeaway": "Control is |0⟩, so CX does nothing: state stays 100% |00⟩.",
                "config": {
                    "num_qubits": 2,
                    "initial_states": ["0", "0"],
                    "gate_sequence": [{"gate": "CX", "target": 1, "control": 0}],
                    "measurement_basis": "Z",
                    "shots": 300,
                    "seed": 42,
                },
            },
            {
                "id": "ctrl_one",
                "label": "Control q₀ = |1⟩, Target q₁ = |0⟩",
                "takeaway": "Control is |1⟩, so CX flips target q₁ from 0 to 1 → 100% |11⟩ (MSB-first: q₁q₀ = 11)!",
                "config": {
                    "num_qubits": 2,
                    "initial_states": ["1", "0"],
                    "gate_sequence": [{"gate": "CX", "target": 1, "control": 0}],
                    "measurement_basis": "Z",
                    "shots": 300,
                    "seed": 42,
                },
            },
            {
                "id": "ctrl_plus",
                "label": "Control q₀ = |+⟩, Target q₁ = |0⟩",
                "takeaway": "Control is in superposition |+⟩! CX flips q₁ only in the |1⟩ branch, entangling q₀ & q₁.",
                "config": {
                    "num_qubits": 2,
                    "initial_states": ["+", "0"],
                    "gate_sequence": [{"gate": "CX", "target": 1, "control": 0}],
                    "measurement_basis": "Z",
                    "shots": 300,
                    "seed": 42,
                },
            },
        ],
        "quiz": {
            "question": "What does CX(control=q₀, target=q₁) do when q₀ = |0⟩ and q₁ = |1⟩?",
            "options": [
                "Flips q₁ to |0⟩",
                "Leaves the state unchanged at |10⟩ (q₁=1, q₀=0)",
                "Flips q₀ to |1⟩",
                "Puts both qubits into superposition",
            ],
            "correct_index": 1,
            "hint": "CX only flips the target when the control qubit is |1⟩.",
            "explanation": (
                "Because the control qubit q₀ is |0⟩, the NOT operation on target q₁ is not triggered, "
                "so q₁ remains |1⟩ and q₀ remains |0⟩."
            ),
        },
    },
    {
        "lesson_id": "quantum-measurement",
        "order": 7,
        "title": "Quantum Measurement",
        "subtitle": "Reading out classical bits from quantum probabilities.",
        "key_terms": [
            {"term": "Shots", "meaning": "How many independent times we prepare and measure a circuit."},
            {"term": "Sampling Noise", "meaning": "Random variation with few shots that shrinks as shots increase (~1/√N)."},
            {"term": "Measurement Basis", "meaning": "Z measures |0⟩/|1⟩; X measures |+⟩/|−⟩; Y measures |+i⟩/|−i⟩."},
        ],
        "short_explanation": (
            "Measuring a quantum state converts fragile amplitudes into classical 0s and 1s. Each single shot "
            "gives one random sample weighted by |α|², while repeating many shots reveals the true probability "
            "distribution—and changing the measurement basis rotates what question we ask."
        ),
        "practical_example": (
            "The Probability Simulator in this app runs N independent shots on a copy of your game circuit "
            "without mutating the board, letting you observe Born-rule convergence."
        ),
        "hint": (
            "Compare '10 Shots' vs '2000 Shots' on |+⟩ in the Z basis to watch Total Variation Distance (TVD) shrink, "
            "then switch to 'X-Basis (|+⟩)' to see 100% deterministic readout!"
        ),
        "experiment_prompt": "Compare low vs high shot counts and Z vs X measurement bases in Qiskit.",
        "experiment_options": [
            {
                "id": "few_shots",
                "label": "10 Shots in Z-Basis (|+⟩)",
                "takeaway": "With only 10 shots, observed counts bounce away from exact 50/50 (higher TVD).",
                "config": {
                    "num_qubits": 1,
                    "initial_states": ["+"],
                    "gate_sequence": [],
                    "measurement_basis": "Z",
                    "shots": 10,
                    "seed": 17,
                },
            },
            {
                "id": "many_shots",
                "label": "2,000 Shots in Z-Basis (|+⟩)",
                "takeaway": "With 2,000 shots, observed frequencies converge tightly toward 50.0% / 50.0%!",
                "config": {
                    "num_qubits": 1,
                    "initial_states": ["+"],
                    "gate_sequence": [],
                    "measurement_basis": "Z",
                    "shots": 2000,
                    "seed": 17,
                },
            },
            {
                "id": "x_basis_readout",
                "label": "200 Shots in X-Basis (|+⟩)",
                "takeaway": "Measuring |+⟩ in the X-basis gives 100% |0⟩ with zero randomness!",
                "config": {
                    "num_qubits": 1,
                    "initial_states": ["+"],
                    "gate_sequence": [],
                    "measurement_basis": "X",
                    "shots": 200,
                    "seed": 17,
                },
            },
        ],
        "quiz": {
            "question": "Why do observed frequencies match theoretical probabilities better at 2,000 shots than at 10 shots?",
            "options": [
                "More shots change the qubit's quantum gates",
                "Random sampling error decreases roughly as 1/√N with more independent shots",
                "10 shots uses classical bits instead of qubits",
                "Qiskit rounds probabilities after 100 shots",
            ],
            "correct_index": 1,
            "hint": "Compare the Total Variation Distance (TVD) between 10 shots and 2,000 shots.",
            "explanation": (
                "Each shot is an independent sample from the Born-rule distribution |α|². By the Law of Large Numbers, "
                "statistical fluctuation shrinks as 1/√N as the number of shots N grows."
            ),
        },
    },
    {
        "lesson_id": "wavefunction-collapse",
        "order": 8,
        "title": "Wavefunction Collapse",
        "subtitle": "How a single measurement locks one definite classical reality.",
        "key_terms": [
            {"term": "Collapse", "meaning": "Projecting a superposition onto one observed classical basis outcome."},
            {"term": "shots=1", "meaning": "A single measurement event—unlike statistics, a real collapse happens once."},
            {"term": "Non-Unitary", "meaning": "Measurement cannot be undone by reversing gates; lost branches are gone."},
        ],
        "short_explanation": (
            "Before measurement, a Bell pair holds two equal possibilities (|00⟩ and |11⟩) at once. "
            "When a single measurement occurs (shots=1), the wavefunction collapses irreversibly onto just ONE "
            "sampled bitstring—locking all entangled qubits into consistent classical values."
        ),
        "practical_example": (
            "When you close a loop on the Quantum Tic-Tac-Toe board, Qiskit runs StatevectorSampler(shots=1). "
            "That single collapsed bitstring permanently locks every square in the connected component!"
        ),
        "hint": (
            "Run 'Single Collapse (Seed 3)' vs 'Single Collapse (Seed 7)' to see two different shots=1 outcomes "
            "(|00⟩ vs |11⟩), then contrast with 'Full Ensemble (500 shots)'."
        ),
        "experiment_prompt": "Trigger single-shot collapse events (shots=1) on an entangled Bell pair.",
        "experiment_options": [
            {
                "id": "collapse_seed_3",
                "label": "Collapse Once (shots=1, Seed A)",
                "takeaway": "One single shot collapsed the entire Bell pair onto one definite bitstring (100% observed count = 1)!",
                "config": {
                    "num_qubits": 2,
                    "initial_states": ["0", "0"],
                    "gate_sequence": [
                        {"gate": "H", "target": 0, "control": None},
                        {"gate": "CX", "target": 1, "control": 0},
                    ],
                    "measurement_basis": "Z",
                    "shots": 1,
                    "seed": 3,
                },
            },
            {
                "id": "collapse_seed_7",
                "label": "Collapse Once (shots=1, Seed B)",
                "takeaway": "A different random collapse picked the partner outcome—consistent across both entangled qubits!",
                "config": {
                    "num_qubits": 2,
                    "initial_states": ["0", "0"],
                    "gate_sequence": [
                        {"gate": "H", "target": 0, "control": None},
                        {"gate": "CX", "target": 1, "control": 0},
                    ],
                    "measurement_basis": "Z",
                    "shots": 1,
                    "seed": 7,
                },
            },
            {
                "id": "ensemble_500",
                "label": "500 Independent Collapses",
                "takeaway": "Repeating 500 fresh collapses recovers the underlying 50% |00⟩ / 50% |11⟩ distribution.",
                "config": {
                    "num_qubits": 2,
                    "initial_states": ["0", "0"],
                    "gate_sequence": [
                        {"gate": "H", "target": 0, "control": None},
                        {"gate": "CX", "target": 1, "control": 0},
                    ],
                    "measurement_basis": "Z",
                    "shots": 500,
                    "seed": 42,
                },
            },
        ],
        "quiz": {
            "question": "Why does Quantum Tic-Tac-Toe run StatevectorSampler with shots=1 when a loop closes?",
            "options": [
                "Because Qiskit only supports shots=1",
                "Because one real collapse must pick a single definite classical outcome for the board",
                "To increase quantum entanglement on the board",
                "To keep the squares in superposition after the loop closes",
            ],
            "correct_index": 1,
            "hint": "Compare 'Collapse Once (shots=1)' vs '500 Independent Collapses'.",
            "explanation": (
                "A physical wavefunction collapse happens once and produces one concrete classical outcome "
                "(one bitstring), which determines which player wins each square in the closed loop."
            ),
        },
    },
    {
        "lesson_id": "quantum-noise",
        "order": 9,
        "title": "Quantum Noise",
        "subtitle": "How hardware errors and decoherence degrade quantum states.",
        "key_terms": [
            {"term": "Decoherence", "meaning": "Loss of quantum superposition/phase due to environmental interaction."},
            {"term": "Purity Tr(ρ²)", "meaning": "1.0 for pure states; drops below 1.0 as noise mixes the state."},
            {"term": "State Fidelity", "meaning": "How close (0 to 1) the noisy state stays to the ideal target state."},
        ],
        "short_explanation": (
            "Real quantum processors are sensitive to heat, stray fields, and gate imperfections. Quantum noise "
            "channels (bit-flip, phase-flip, depolarizing, amplitude damping) shrink the Bloch vector inward, "
            "lower purity below 1.0, and leak probability into unwanted outcomes."
        ),
        "practical_example": (
            "In our Noise Lab, you can apply Qiskit Kraus noise channels to your game circuit—while normal "
            "Quantum Tic-Tac-Toe gameplay stays ideal so rules remain fair and clean."
        ),
        "hint": (
            "Compare 'Ideal Bell Pair' (Purity = 1.000) with 'Depolarizing p=0.25' and 'Heavy Noise p=0.60'—watch "
            "|01⟩ and |10⟩ errors creep in while Purity and Fidelity drop!"
        ),
        "experiment_prompt": "Apply Qiskit Kraus noise channels to a Bell pair and inspect Purity & Fidelity loss.",
        "experiment_options": [
            {
                "id": "ideal_bell",
                "label": "Ideal Bell Pair (No Noise)",
                "takeaway": "Zero errors: Purity = 1.000, Fidelity = 1.000, and 0% probability in |01⟩ or |10⟩.",
                "config": {
                    "num_qubits": 2,
                    "initial_states": ["0", "0"],
                    "gate_sequence": [
                        {"gate": "H", "target": 0, "control": None},
                        {"gate": "CX", "target": 1, "control": 0},
                    ],
                    "measurement_basis": "Z",
                    "shots": 500,
                    "seed": 42,
                    "noise": {"enabled": False, "channel": "depolarizing", "probability": 0.0},
                },
            },
            {
                "id": "depol_mild",
                "label": "Depolarizing Noise (p = 0.20)",
                "takeaway": "Purity and Fidelity drop as depolarizing noise introduces erroneous |01⟩ and |10⟩ outcomes!",
                "config": {
                    "num_qubits": 2,
                    "initial_states": ["0", "0"],
                    "gate_sequence": [
                        {"gate": "H", "target": 0, "control": None},
                        {"gate": "CX", "target": 1, "control": 0},
                    ],
                    "measurement_basis": "Z",
                    "shots": 500,
                    "seed": 42,
                    "noise": {"enabled": True, "channel": "depolarizing", "probability": 0.2},
                },
            },
            {
                "id": "amp_damp",
                "label": "Amplitude Damping (γ = 0.45)",
                "takeaway": "Energy decay pulls |1⟩ toward |0⟩, making |00⟩ much more likely than |11⟩!",
                "config": {
                    "num_qubits": 2,
                    "initial_states": ["0", "0"],
                    "gate_sequence": [
                        {"gate": "H", "target": 0, "control": None},
                        {"gate": "CX", "target": 1, "control": 0},
                    ],
                    "measurement_basis": "Z",
                    "shots": 500,
                    "seed": 42,
                    "noise": {"enabled": True, "channel": "amplitude_damping", "probability": 0.45},
                },
            },
        ],
        "quiz": {
            "question": "What happens to a pure quantum state's Purity Tr(ρ²) when depolarizing noise is applied?",
            "options": [
                "It stays exactly 1.000",
                "It drops below 1.000 because the state becomes a statistical mixture",
                "It increases above 1.000",
                "It immediately becomes 0.000 for any small noise",
            ],
            "correct_index": 1,
            "hint": "Compare Purity between 'Ideal Bell Pair' and 'Depolarizing Noise (p = 0.20)'.",
            "explanation": (
                "Pure states have Purity = 1.0. Noise turns a coherent quantum state into a mixed density matrix ρ, "
                "causing Purity Tr(ρ²) and State Fidelity to drop below 1.0."
            ),
        },
    },
    {
        "lesson_id": "quantum-circuits",
        "order": 10,
        "title": "Quantum Circuits",
        "subtitle": "Composing gates across multiple qubits into complete quantum programs.",
        "key_terms": [
            {"term": "Circuit Depth", "meaning": "Number of sequential time layers of gates from start to finish."},
            {"term": "GHZ State", "meaning": "A 3+ qubit entangled state (|000⟩ + |111⟩)/√2."},
            {"term": "Wire", "meaning": "Horizontal timeline representing one qubit evolving from left to right."},
        ],
        "short_explanation": (
            "A quantum circuit reads left to right: each horizontal wire is a qubit, gates act sequentially "
            "(forming circuit depth), and measurements at the end extract classical results. Putting H and CX "
            "together across 3 qubits creates a GHZ state where all 3 qubits lock together!"
        ),
        "practical_example": (
            "Quantum Tic-Tac-Toe builds an 18-qubit circuit step-by-step across the whole game, and you can "
            "design your own multi-qubit circuits anytime in the Experiment Studio!"
        ),
        "hint": (
            "Run '3-Qubit GHZ State' to see only |000⟩ and |111⟩ at 50% each, vs 'Uniform 3-Qubit (H, H, H)' "
            "where all 8 states share 12.5% probability."
        ),
        "experiment_prompt": "Run multi-qubit circuits in Qiskit and inspect circuit depth & outcome patterns.",
        "experiment_options": [
            {
                "id": "ghz_3q",
                "label": "3-Qubit GHZ Circuit",
                "takeaway": "Depth 3: H(q₀) + CX(q₀→q₁) + CX(q₁→q₂) entangles all 3 qubits into 50% |000⟩ & 50% |111⟩!",
                "config": {
                    "num_qubits": 3,
                    "initial_states": ["0", "0", "0"],
                    "gate_sequence": [
                        {"gate": "H", "target": 0, "control": None},
                        {"gate": "CX", "target": 1, "control": 0},
                        {"gate": "CX", "target": 2, "control": 1},
                    ],
                    "measurement_basis": "Z",
                    "shots": 600,
                    "seed": 42,
                },
            },
            {
                "id": "uniform_3q",
                "label": "Uniform 3-Qubit (H on all)",
                "takeaway": "Depth 1 (all H gates run in parallel!): creates 2³ = 8 equal states at 12.5% each.",
                "config": {
                    "num_qubits": 3,
                    "initial_states": ["0", "0", "0"],
                    "gate_sequence": [
                        {"gate": "H", "target": 0, "control": None},
                        {"gate": "H", "target": 1, "control": None},
                        {"gate": "H", "target": 2, "control": None},
                    ],
                    "measurement_basis": "Z",
                    "shots": 600,
                    "seed": 42,
                },
            },
            {
                "id": "swap_circuit",
                "label": "State Transfer (X + SWAP)",
                "takeaway": "Applying X on q₀ then SWAP(q₀, q₂) moves the |1⟩ excitation across the circuit to q₂!",
                "config": {
                    "num_qubits": 3,
                    "initial_states": ["0", "0", "0"],
                    "gate_sequence": [
                        {"gate": "X", "target": 0, "control": None},
                        {"gate": "SWAP", "target": 2, "control": 0},
                    ],
                    "measurement_basis": "Z",
                    "shots": 600,
                    "seed": 42,
                },
            },
        ],
        "quiz": {
            "question": "Why does applying H on q₀, q₁, and q₂ simultaneously have Circuit Depth 1 instead of Depth 3?",
            "options": [
                "Because H gates do not count toward depth",
                "Because gates on different qubits can execute in parallel in the same time step",
                "Because 3 qubits only have 1 wire",
                "Because Qiskit deletes duplicate H gates",
            ],
            "correct_index": 1,
            "hint": "Run 'Uniform 3-Qubit (H on all)' and check Circuit Depth vs '3-Qubit GHZ Circuit'.",
            "explanation": (
                "Circuit depth measures the longest path of dependent operations. Since H(q₀), H(q₁), and H(q₂) "
                "act on separate wires, they run in parallel in a single layer (depth = 1)."
            ),
        },
    },
)

LESSON_BY_ID: dict[str, dict[str, Any]] = {
    lesson["lesson_id"]: lesson for lesson in LEARNING_LESSONS
}


class LessonNotFoundError(KeyError):
    """Raised when a requested learning module ID does not exist."""


@dataclass
class LearningProgressState:
    """Tracks beginner lesson progress, completed indicators, and quiz scores."""

    completed_lessons: set[str] = field(default_factory=set)
    explored_experiments: dict[str, set[str]] = field(default_factory=dict)
    quiz_results: dict[str, dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        total_lessons = len(LEARNING_LESSONS)
        completed_count = len(self.completed_lessons)
        correct_quizzes = sum(
            1 for q in self.quiz_results.values() if q.get("correct") is True
        )
        attempted_quizzes = len(self.quiz_results)
        return {
            "total_lessons": total_lessons,
            "completed_count": completed_count,
            "completion_percentage": round((completed_count / total_lessons) * 100.0, 1),
            "completed_lessons": sorted(self.completed_lessons),
            "explored_experiments": {
                lid: sorted(opts) for lid, opts in self.explored_experiments.items()
            },
            "quiz_score": correct_quizzes,
            "quiz_attempted": attempted_quizzes,
            "total_questions": total_lessons,
            "quiz_results": copy.deepcopy(self.quiz_results),
        }


class LearningModeService:
    """Thread-safe service delivering guided Qiskit-backed quantum lessons and tracking progress."""

    def __init__(self) -> None:
        self._progress = LearningProgressState()
        self._lock = threading.RLock()

    def _lesson_summary(self, lesson: dict[str, Any], progress: LearningProgressState) -> dict[str, Any]:
        lid = lesson["lesson_id"]
        quiz_res = progress.quiz_results.get(lid)
        explored = sorted(progress.explored_experiments.get(lid, set()))
        return {
            "lesson_id": lid,
            "order": lesson["order"],
            "title": lesson["title"],
            "subtitle": lesson["subtitle"],
            "completed": lid in progress.completed_lessons,
            "experiment_explored": len(explored) > 0,
            "explored_options": explored,
            "quiz_answered": quiz_res is not None,
            "quiz_correct": bool(quiz_res and quiz_res.get("correct")),
        }

    def _public_lesson(self, lesson: dict[str, Any], progress: LearningProgressState) -> dict[str, Any]:
        lid = lesson["lesson_id"]
        quiz_raw = lesson["quiz"]
        quiz_res = progress.quiz_results.get(lid)
        return {
            "lesson_id": lid,
            "order": lesson["order"],
            "title": lesson["title"],
            "subtitle": lesson["subtitle"],
            "key_terms": copy.deepcopy(lesson["key_terms"]),
            "short_explanation": lesson["short_explanation"],
            "practical_example": lesson["practical_example"],
            "hint": lesson["hint"],
            "experiment_prompt": lesson["experiment_prompt"],
            "experiment_options": copy.deepcopy(lesson["experiment_options"]),
            "quiz": {
                "question": quiz_raw["question"],
                "options": list(quiz_raw["options"]),
                "hint": quiz_raw["hint"],
                # Reveal explanation & correct index once answered correctly (or attempted)
                "answered": quiz_res is not None,
                "selected_index": quiz_res["selected_index"] if quiz_res else None,
                "is_correct": quiz_res["correct"] if quiz_res else None,
                "correct_index": quiz_raw["correct_index"] if quiz_res else None,
                "explanation": quiz_raw["explanation"] if quiz_res else None,
            },
            "completed": lid in progress.completed_lessons,
            "explored_options": sorted(progress.explored_experiments.get(lid, set())),
        }

    def list_modules(self) -> dict[str, Any]:
        """Return all 10 beginner modules with completion indicators and quiz score."""
        with self._lock:
            modules = [
                self._lesson_summary(lesson, self._progress)
                for lesson in LEARNING_LESSONS
            ]
            return {
                "progress": self._progress.to_dict(),
                "modules": modules,
            }

    def get_module(self, lesson_id: str) -> dict[str, Any]:
        """Return one module's full content and execute its first demonstration in Qiskit."""
        lesson = LESSON_BY_ID.get(lesson_id)
        if lesson is None:
            raise LessonNotFoundError(f"Learning module '{lesson_id}' was not found.")

        default_opt = lesson["experiment_options"][0]
        raw_sim = execute_experiment_config(default_opt["config"])
        sim_clean = {k: copy.deepcopy(v) for k, v in raw_sim.items() if not k.startswith("_")}

        with self._lock:
            return {
                "lesson": self._public_lesson(lesson, self._progress),
                "initial_experiment": {
                    "option_id": default_opt["id"],
                    "label": default_opt["label"],
                    "takeaway": default_opt["takeaway"],
                    "simulation": sim_clean,
                },
                "progress": self._progress.to_dict(),
            }

    def run_lesson_experiment(
        self,
        lesson_id: str,
        option_id: str | None = None,
        shots_override: int | None = None,
        noise_probability_override: float | None = None,
    ) -> dict[str, Any]:
        """Execute a lesson's interactive experiment using the real Qiskit engine."""
        lesson = LESSON_BY_ID.get(lesson_id)
        if lesson is None:
            raise LessonNotFoundError(f"Learning module '{lesson_id}' was not found.")

        options = lesson["experiment_options"]
        chosen_opt = options[0]
        if option_id is not None:
            matches = [opt for opt in options if opt["id"] == option_id]
            if not matches:
                raise ValueError(
                    f"Unknown experiment option '{option_id}' for lesson '{lesson_id}'."
                )
            chosen_opt = matches[0]

        cfg = copy.deepcopy(chosen_opt["config"])
        if shots_override is not None:
            cfg["shots"] = shots_override
        if noise_probability_override is not None:
            noise_cfg = cfg.get("noise") or {
                "enabled": True,
                "channel": "depolarizing",
                "probability": 0.2,
            }
            noise_cfg["enabled"] = noise_probability_override > 0.0
            noise_cfg["probability"] = float(noise_probability_override)
            cfg["noise"] = noise_cfg

        raw_sim = execute_experiment_config(cfg)
        sim_clean = {k: copy.deepcopy(v) for k, v in raw_sim.items() if not k.startswith("_")}

        with self._lock:
            self._progress.explored_experiments.setdefault(lesson_id, set()).add(
                chosen_opt["id"]
            )
            progress_dict = self._progress.to_dict()

        return {
            "lesson_id": lesson_id,
            "option_id": chosen_opt["id"],
            "label": chosen_opt["label"],
            "takeaway": chosen_opt["takeaway"],
            "simulation": sim_clean,
            "progress": progress_dict,
        }

    def submit_quiz_answer(self, lesson_id: str, selected_index: int) -> dict[str, Any]:
        """Evaluate a lesson's knowledge-check answer, update score & completion indicator."""
        lesson = LESSON_BY_ID.get(lesson_id)
        if lesson is None:
            raise LessonNotFoundError(f"Learning module '{lesson_id}' was not found.")

        quiz = lesson["quiz"]
        num_options = len(quiz["options"])
        if not (0 <= selected_index < num_options):
            raise ValueError(
                f"selected_index must be between 0 and {num_options - 1}."
            )

        is_correct = selected_index == quiz["correct_index"]

        with self._lock:
            self._progress.quiz_results[lesson_id] = {
                "selected_index": selected_index,
                "correct": is_correct,
            }
            if is_correct:
                self._progress.completed_lessons.add(lesson_id)
            progress_dict = self._progress.to_dict()

        return {
            "lesson_id": lesson_id,
            "selected_index": selected_index,
            "correct": is_correct,
            "correct_index": quiz["correct_index"],
            "explanation": quiz["explanation"],
            "completed": lesson_id in progress_dict["completed_lessons"],
            "progress": progress_dict,
        }

    def reset_progress(self) -> dict[str, Any]:
        """Reset all lesson progress and quiz scores."""
        with self._lock:
            self._progress = LearningProgressState()
            return self._progress.to_dict()
