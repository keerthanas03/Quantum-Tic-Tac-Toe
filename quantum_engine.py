"""Quantum Tic-Tac-Toe game engine powered by Qiskit v2.x and NetworkX."""

from __future__ import annotations

from collections import deque
from typing import Any

import networkx as nx
from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister
from qiskit.primitives import StatevectorSampler

WINNING_LINES: tuple[tuple[int, int, int], ...] = (
    (0, 1, 2),
    (3, 4, 5),
    (6, 7, 8),
    (0, 3, 6),
    (1, 4, 7),
    (2, 5, 8),
    (0, 4, 8),
    (2, 4, 6),
)


class QuantumTicTacToeEngine:
    """Manages Quantum Tic-Tac-Toe board state, entanglement graph, and Qiskit circuit."""

    NUM_CELLS = 9
    MAX_MOVES = 9

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        """Reset board, entanglement graph, and Qiskit QuantumCircuit for a new game."""
        self.board: list[str | None] = [None] * self.NUM_CELLS
        self.graph: nx.Graph = nx.Graph()
        self.graph.add_nodes_from(range(self.NUM_CELLS))

        self.q = QuantumRegister(self.NUM_CELLS, "q")
        self.m = QuantumRegister(self.MAX_MOVES, "m")
        self.c = ClassicalRegister(self.NUM_CELLS, "c")
        self.qc = QuantumCircuit(self.q, self.m, self.c)

        self.current_player: str = "X"
        self.move_count: int = 0
        self.winner: str | None = None
        self.winning_line: list[int] | None = None
        self.last_event: str = "New game started. Player X's turn."
        self.event_log: list[dict[str, Any]] = [
            {"id": 0, "type": "info", "message": "New game started. Player X goes first."}
        ]
        self.last_collapse: dict[str, Any] | None = None
        self._collapsed_cells_info: dict[int, dict[str, Any]] = {}

    def apply_quantum_move(
        self,
        cell_a: int,
        cell_b: int,
        player: str,
        move_id: int,
    ) -> None:
        """Apply a superposition move across cell_a and cell_b on the circuit and graph."""
        self._validate_move_inputs(cell_a, cell_b, player)
        if self.move_count >= self.MAX_MOVES:
            raise ValueError("Maximum number of quantum moves (9) reached.")

        ancilla_idx = self.move_count
        ancilla_qubit = self.m[ancilla_idx]

        # Entangle ancilla qubit m with cell_a and cell_b so exactly one branch flips on collapse.
        self.qc.h(ancilla_qubit)
        self.qc.cx(ancilla_qubit, self.q[cell_a])
        self.qc.x(ancilla_qubit)
        self.qc.cx(ancilla_qubit, self.q[cell_b])
        self.qc.x(ancilla_qubit)

        move_record = {
            "move_id": move_id,
            "player": player,
            "cell_a": cell_a,
            "cell_b": cell_b,
            "ancilla_idx": ancilla_idx,
        }

        if self.graph.has_edge(cell_a, cell_b):
            edge_data = self.graph[cell_a][cell_b]
            edge_data["moves"].append(move_record)
            edge_data["move_id"] = move_id
            edge_data["player"] = player
        else:
            self.graph.add_edge(
                cell_a,
                cell_b,
                move_id=move_id,
                player=player,
                moves=[move_record],
            )

        self.move_count += 1

    def check_cycle(self) -> list[int] | None:
        """Return cycle node indices if a closed entanglement loop exists, else None."""
        cycles = nx.cycle_basis(self.graph)
        if cycles:
            return list(cycles[0])

        # A simple nx.Graph collapses parallel edges into one; check for 2-node parallel cycles.
        for u, v, data in self.graph.edges(data=True):
            if len(data.get("moves", [])) >= 2:
                return [u, v]

        return None

    def resolve_collapse(self, cycle_nodes: list[int]) -> dict[str, Any]:
        """Measure entangled qubits via StatevectorSampler(shots=1) and collapse the component."""
        if not cycle_nodes:
            raise ValueError("cycle_nodes must not be empty.")

        component_nodes_set: set[int] = set()
        for node in cycle_nodes:
            if node in self.graph:
                component_nodes_set.update(nx.node_connected_component(self.graph, node))

        component_nodes = sorted(component_nodes_set)
        if not component_nodes:
            raise ValueError("No connected component found for the given cycle_nodes.")

        for node in component_nodes:
            self.qc.measure(self.q[node], self.c[node])

        sampler = StatevectorSampler()
        result = sampler.run([self.qc], shots=1).result()
        bitstring: str = result[0].data.c.get_bitstrings()[0]

        # Qiskit bitstrings are big-endian (c[8]..c[0]), so cell i sits at index (NUM_CELLS - 1 - i).
        measured_bits = {
            node: int(bitstring[self.NUM_CELLS - 1 - node])
            for node in component_nodes
        }

        assignments = self._assign_component_moves(
            cycle_nodes=cycle_nodes,
            component_nodes=component_nodes,
            measured_bits=measured_bits,
        )

        collapsed_cells: dict[int, str] = {}
        for cell, move_record in assignments.items():
            player = move_record["player"]
            self.board[cell] = player
            collapsed_cells[cell] = player
            self._collapsed_cells_info[cell] = {
                "player": player,
                "move_id": move_record["move_id"],
            }

        edges_to_remove = list(self.graph.edges(component_nodes))
        self.graph.remove_edges_from(edges_to_remove)

        return {
            "bitstring": bitstring,
            "board": list(self.board),
            "cycle_nodes": list(cycle_nodes),
            "component_nodes": component_nodes,
            "measured_bits": measured_bits,
            "collapsed_cells": collapsed_cells,
        }

    def check_winner(self) -> str | None:
        """Check classical marks only for a 3-in-a-row win or a draw."""
        x_lines = [
            list(line)
            for line in WINNING_LINES
            if all(self.board[idx] == "X" for idx in line)
        ]
        o_lines = [
            list(line)
            for line in WINNING_LINES
            if all(self.board[idx] == "O" for idx in line)
        ]

        if x_lines and o_lines:
            self.winner = "DRAW"
            self.winning_line = None
            return self.winner

        if x_lines:
            self.winner = "X"
            self.winning_line = x_lines[0]
            return self.winner

        if o_lines:
            self.winner = "O"
            self.winning_line = o_lines[0]
            return self.winner

        empty_cells = sum(1 for cell in self.board if cell is None)
        # Quantum moves require two distinct uncollapsed cells; < 2 empty cells ends the game.
        if empty_cells < 2 and self.graph.number_of_edges() == 0:
            self.winner = "DRAW"
            self.winning_line = None
            return self.winner

        self.winner = None
        self.winning_line = None
        return None

    def make_move(self, cell_a: int, cell_b: int) -> dict[str, Any]:
        """Validate and execute one player's quantum move, resolving any cycle collapse."""
        if self.winner is not None:
            raise ValueError(f"Game is already over (result: {self.winner}).")

        player = self.current_player
        move_id = self.move_count + 1
        self.apply_quantum_move(cell_a, cell_b, player, move_id)

        event_parts = [
            f"Player {player} placed quantum move #{move_id} on cells ({cell_a}, {cell_b})."
        ]
        self.event_log.append(
            {
                "id": len(self.event_log),
                "type": "move",
                "player": player,
                "move_id": move_id,
                "message": f"Move #{move_id}: Player {player} placed a spooky mark on Cell {cell_a} and Cell {cell_b}.",
            }
        )
        self.last_collapse = None

        cycle_nodes = self.check_cycle()
        if cycle_nodes is not None:
            collapse_result = self.resolve_collapse(cycle_nodes)
            self.last_collapse = collapse_result
            collapsed_summary = ", ".join(
                f"Cell {cell} = {mark}"
                for cell, mark in sorted(collapse_result["collapsed_cells"].items())
            )
            event_parts.append(
                f"Cycle detected at {cycle_nodes}! Collapsed with bitstring "
                f"'{collapse_result['bitstring']}': {collapsed_summary}."
            )
            self.event_log.append(
                {
                    "id": len(self.event_log),
                    "type": "collapse",
                    "bitstring": collapse_result["bitstring"],
                    "message": f"Loop detected on cells [{', '.join(map(str, cycle_nodes))}]! Collapsed (|{collapse_result['bitstring']}⟩) → {collapsed_summary}.",
                }
            )

        winner = self.check_winner()
        if winner == "DRAW":
            event_parts.append("Game ended in a DRAW.")
            self.event_log.append(
                {
                    "id": len(self.event_log),
                    "type": "draw",
                    "message": "Game ended in a draw with no classical 3-in-a-row.",
                }
            )
        elif winner in ("X", "O"):
            event_parts.append(f"Player {winner} wins!")
            line_str = ", ".join(map(str, self.winning_line or []))
            self.event_log.append(
                {
                    "id": len(self.event_log),
                    "type": "win",
                    "player": winner,
                    "message": f"Player {winner} wins with a classical 3-in-a-row on cells ({line_str})!",
                }
            )
        else:
            self.current_player = "O" if player == "X" else "X"

        self.last_event = " ".join(event_parts)
        return self.get_state()

    def get_quantum_marks(self) -> list[list[dict[str, Any]]]:
        """Return active spooky/quantum marks per cell (0-8)."""
        marks: list[list[dict[str, Any]]] = [[] for _ in range(self.NUM_CELLS)]
        for u, v, data in self.graph.edges(data=True):
            for move in data.get("moves", []):
                marks[u].append(
                    {
                        "move_id": move["move_id"],
                        "player": move["player"],
                        "paired_cell": v,
                    }
                )
                marks[v].append(
                    {
                        "move_id": move["move_id"],
                        "player": move["player"],
                        "paired_cell": u,
                    }
                )
        for cell_marks in marks:
            cell_marks.sort(key=lambda item: item["move_id"])
        return marks

    def get_graph_data(self) -> dict[str, Any]:
        """Serialize entanglement graph nodes and edges."""
        nodes = [
            {
                "id": node,
                "classical_mark": self.board[node],
            }
            for node in sorted(self.graph.nodes())
        ]
        edges: list[dict[str, Any]] = []
        for u, v, data in self.graph.edges(data=True):
            for move in data.get("moves", []):
                edges.append(
                    {
                        "source": u,
                        "target": v,
                        "move_id": move["move_id"],
                        "player": move["player"],
                    }
                )
        edges.sort(key=lambda edge: edge["move_id"])
        return {"nodes": nodes, "edges": edges}

    def get_state(self) -> dict[str, Any]:
        """Return full serializable game state."""
        return {
            "classical_marks": list(self.board),
            "quantum_marks": self.get_quantum_marks(),
            "graph": self.get_graph_data(),
            "current_player": self.current_player,
            "winner": self.winner,
            "winning_line": self.winning_line,
            "game_over": self.winner is not None,
            "move_count": self.move_count,
            "last_event": self.last_event,
            "event_log": list(self.event_log),
            "last_collapse": self.last_collapse,
        }

    def get_circuit_diagram(self) -> str:
        """Return a text diagram of the current Qiskit QuantumCircuit."""
        return str(self.qc.draw(output="text"))

    def _validate_move_inputs(self, cell_a: int, cell_b: int, player: str) -> None:
        if player not in ("X", "O"):
            raise ValueError("Player must be 'X' or 'O'.")
        if not (0 <= cell_a < self.NUM_CELLS and 0 <= cell_b < self.NUM_CELLS):
            raise ValueError("Cell indices must be between 0 and 8.")
        if cell_a == cell_b:
            raise ValueError("cell_a and cell_b must be distinct cells.")
        if self.board[cell_a] is not None:
            raise ValueError(f"Cell {cell_a} is already classically marked.")
        if self.board[cell_b] is not None:
            raise ValueError(f"Cell {cell_b} is already classically marked.")

    def _assign_component_moves(
        self,
        cycle_nodes: list[int],
        component_nodes: list[int],
        measured_bits: dict[int, int],
    ) -> dict[int, dict[str, Any]]:
        """Orient edges in the unicyclic component using the measured qubit bitstring."""
        assignments: dict[int, dict[str, Any]] = {}
        remaining_moves: list[dict[str, Any]] = []

        for u, v, data in self.graph.edges(component_nodes, data=True):
            remaining_moves.extend(data.get("moves", []))

        # Seed the cycle orientation from the first cycle edge using the measured bit.
        u0 = cycle_nodes[0]
        u1 = cycle_nodes[1] if len(cycle_nodes) > 1 else u0
        seed_moves = [
            m
            for m in remaining_moves
            if {m["cell_a"], m["cell_b"]} == {u0, u1}
        ]

        if seed_moves:
            first_move = seed_moves[0]
            remaining_moves.remove(first_move)
            chosen_cell = u0 if measured_bits.get(u0, 1) == 1 else u1
            assignments[chosen_cell] = first_move

        # Cascade forced assignments whenever one endpoint of a move is already occupied.
        queue: deque[int] = deque(assignments.keys())
        while remaining_moves:
            progressed = False
            while queue:
                occupied = queue.popleft()
                incident = [
                    m
                    for m in remaining_moves
                    if m["cell_a"] == occupied or m["cell_b"] == occupied
                ]
                for move in incident:
                    other = move["cell_b"] if move["cell_a"] == occupied else move["cell_a"]
                    if other not in assignments:
                        assignments[other] = move
                        remaining_moves.remove(move)
                        queue.append(other)
                        progressed = True

            if remaining_moves and not progressed:
                # Fallback if multiple cycles ever coexist: orient next unassigned move by bit.
                move = remaining_moves.pop(0)
                a, b = move["cell_a"], move["cell_b"]
                if a not in assignments and b not in assignments:
                    target = a if measured_bits.get(a, 1) == 1 else b
                    assignments[target] = move
                    queue.append(target)
                elif a not in assignments:
                    assignments[a] = move
                    queue.append(a)
                elif b not in assignments:
                    assignments[b] = move
                    queue.append(b)

        return assignments
