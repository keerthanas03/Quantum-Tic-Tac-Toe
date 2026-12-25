"""Public-information Quantum Tic-Tac-Toe state evaluation and collapse-branch analysis."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any

import networkx as nx

from quantum_engine import WINNING_LINES, QuantumTicTacToeEngine

CORNER_CELLS = (0, 2, 6, 8)
CENTER_CELL = 4


@dataclass
class QuantumGameSnapshot:
    """Observable-only snapshot of a Quantum Tic-Tac-Toe state (no hidden circuit access)."""

    board: list[str | None]
    edges: list[dict[str, Any]]
    current_player: str
    move_count: int
    graph: nx.Graph = field(init=False)

    def __post_init__(self) -> None:
        self.graph = nx.Graph()
        self.graph.add_nodes_from(range(9))
        for move in self.edges:
            a, b = move["cell_a"], move["cell_b"]
            if self.graph.has_edge(a, b):
                self.graph[a][b]["moves"].append(dict(move))
            else:
                self.graph.add_edge(a, b, moves=[dict(move)])

    @classmethod
    def from_engine(cls, engine: QuantumTicTacToeEngine) -> QuantumGameSnapshot:
        """Build a snapshot strictly from public board, graph edges, turn, and move_count."""
        public_edges: list[dict[str, Any]] = []
        for _, _, data in engine.graph.edges(data=True):
            for move in data.get("moves", []):
                public_edges.append(
                    {
                        "move_id": move["move_id"],
                        "player": move["player"],
                        "cell_a": move["cell_a"],
                        "cell_b": move["cell_b"],
                    }
                )
        public_edges.sort(key=lambda m: m["move_id"])
        return cls(
            board=list(engine.board),
            edges=public_edges,
            current_player=engine.current_player,
            move_count=engine.move_count,
        )

    def clone(self) -> QuantumGameSnapshot:
        """Return an independent deep copy of this snapshot."""
        return QuantumGameSnapshot(
            board=list(self.board),
            edges=[dict(m) for m in self.edges],
            current_player=self.current_player,
            move_count=self.move_count,
        )


def get_legal_quantum_moves(snapshot: QuantumGameSnapshot) -> list[tuple[int, int]]:
    """Return all legal (cell_a, cell_b) moves validated against Quantum Tic-Tac-Toe rules."""
    if snapshot.move_count >= 9 or check_classical_winner(snapshot.board) is not None:
        return []
    empty = [idx for idx, mark in enumerate(snapshot.board) if mark is None]
    if len(empty) < 2:
        return []
    return [(empty[i], empty[j]) for i in range(len(empty)) for j in range(i + 1, len(empty))]


def check_classical_winner(board: list[str | None]) -> str | None:
    """Evaluate classical-only winning lines and draw states on `board`."""
    x_win = any(all(board[idx] == "X" for idx in line) for line in WINNING_LINES)
    o_win = any(all(board[idx] == "O" for idx in line) for line in WINNING_LINES)
    if x_win and o_win:
        return "DRAW"
    if x_win:
        return "X"
    if o_win:
        return "O"
    if sum(1 for cell in board if cell is None) < 2:
        return "DRAW"
    return None


def _detect_cycle(graph: nx.Graph) -> list[int] | None:
    cycles = nx.cycle_basis(graph)
    if cycles:
        return list(cycles[0])
    for u, v, data in graph.edges(data=True):
        if len(data.get("moves", [])) >= 2:
            return [u, v]
    return None


def _resolve_branch_assignment(
    graph: nx.Graph,
    cycle_nodes: list[int],
    component_nodes: list[int],
    seed_choice: int,
) -> dict[int, str]:
    """Resolve one of the two valid cycle orientations (seed_choice in {0, 1}) + cascade."""
    remaining_moves: list[dict[str, Any]] = []
    for _, _, data in graph.edges(component_nodes, data=True):
        remaining_moves.extend(data.get("moves", []))

    assignments: dict[int, dict[str, Any]] = {}
    u0 = cycle_nodes[0]
    u1 = cycle_nodes[1] if len(cycle_nodes) > 1 else u0
    seed_moves = [m for m in remaining_moves if {m["cell_a"], m["cell_b"]} == {u0, u1}]

    if seed_moves:
        first_move = seed_moves[0]
        remaining_moves.remove(first_move)
        chosen = u0 if seed_choice == 0 else u1
        assignments[chosen] = first_move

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
            move = remaining_moves.pop(0)
            a, b = move["cell_a"], move["cell_b"]
            target = a if (seed_choice == 0 and a not in assignments) else b
            if target not in assignments:
                assignments[target] = move
                queue.append(target)

    return {cell: move["player"] for cell, move in assignments.items()}


def simulate_move_outcomes(
    snapshot: QuantumGameSnapshot,
    cell_a: int,
    cell_b: int,
    player: str | None = None,
) -> tuple[bool, list[QuantumGameSnapshot]]:
    """Apply (cell_a, cell_b) to a cloned snapshot, returning (triggered_collapse, branches)."""
    mover = player or snapshot.current_player
    if not (0 <= cell_a < 9 and 0 <= cell_b < 9) or cell_a == cell_b:
        raise ValueError("Candidate move cells must be distinct indices in 0..8.")
    if snapshot.board[cell_a] is not None or snapshot.board[cell_b] is not None:
        raise ValueError("Candidate move targets an already collapsed cell.")

    next_snap = snapshot.clone()
    move_id = next_snap.move_count + 1
    new_edge = {
        "move_id": move_id,
        "player": mover,
        "cell_a": cell_a,
        "cell_b": cell_b,
    }
    next_snap.edges.append(new_edge)
    next_snap.move_count += 1
    next_snap.current_player = "O" if mover == "X" else "X"

    # Rebuild graph to check cycle
    next_snap = QuantumGameSnapshot(
        board=next_snap.board,
        edges=next_snap.edges,
        current_player=next_snap.current_player,
        move_count=next_snap.move_count,
    )

    cycle_nodes = _detect_cycle(next_snap.graph)
    if cycle_nodes is None:
        return False, [next_snap]

    component_nodes_set: set[int] = set()
    for node in cycle_nodes:
        component_nodes_set.update(nx.node_connected_component(next_snap.graph, node))
    component_nodes = sorted(component_nodes_set)

    branches: list[QuantumGameSnapshot] = []
    for seed_choice in (0, 1):
        branch_board = list(next_snap.board)
        collapsed = _resolve_branch_assignment(
            next_snap.graph,
            cycle_nodes=cycle_nodes,
            component_nodes=component_nodes,
            seed_choice=seed_choice,
        )
        for cell, mark in collapsed.items():
            branch_board[cell] = mark

        remaining_edges = [
            dict(m)
            for m in next_snap.edges
            if m["cell_a"] not in component_nodes_set and m["cell_b"] not in component_nodes_set
        ]
        branches.append(
            QuantumGameSnapshot(
                board=branch_board,
                edges=remaining_edges,
                current_player=next_snap.current_player,
                move_count=next_snap.move_count,
            )
        )

    return True, branches


def evaluate_board_heuristic(snapshot: QuantumGameSnapshot, ai_player: str) -> float:
    """Score a public QuantumGameSnapshot from `ai_player`'s perspective."""
    opponent = "O" if ai_player == "X" else "X"
    winner = check_classical_winner(snapshot.board)
    if winner == ai_player:
        return 100.0
    if winner == opponent:
        return -100.0
    if winner == "DRAW":
        return 0.0

    score = 0.0

    # Spooky presence per cell
    spooky_by_cell: list[dict[str, int]] = [{"X": 0, "O": 0} for _ in range(9)]
    for move in snapshot.edges:
        spooky_by_cell[move["cell_a"]][move["player"]] += 1
        spooky_by_cell[move["cell_b"]][move["player"]] += 1

    # Evaluate classical & spooky threats across the 8 winning lines
    for line in WINNING_LINES:
        ai_classical = sum(1 for c in line if snapshot.board[c] == ai_player)
        opp_classical = sum(1 for c in line if snapshot.board[c] == opponent)

        if ai_classical > 0 and opp_classical > 0:
            continue  # Blocked line for both

        ai_spooky = sum(
            spooky_by_cell[c][ai_player] for c in line if snapshot.board[c] is None
        )
        opp_spooky = sum(
            spooky_by_cell[c][opponent] for c in line if snapshot.board[c] is None
        )

        if opp_classical == 0:
            if ai_classical == 2:
                score += 18.0
            elif ai_classical == 1:
                score += 4.5
            score += ai_spooky * 2.2

        if ai_classical == 0:
            if opp_classical == 2:
                score -= 22.0
            elif opp_classical == 1:
                score -= 5.0
            score -= opp_spooky * 2.4

    # Positional bonuses for classical control and active spooky center/corners
    if snapshot.board[CENTER_CELL] == ai_player:
        score += 4.0
    elif snapshot.board[CENTER_CELL] == opponent:
        score -= 4.0
    else:
        score += 1.2 * (spooky_by_cell[CENTER_CELL][ai_player] - spooky_by_cell[CENTER_CELL][opponent])

    for corner in CORNER_CELLS:
        if snapshot.board[corner] == ai_player:
            score += 2.0
        elif snapshot.board[corner] == opponent:
            score -= 2.0

    # Check if opponent can close an immediate winning cycle on their next move
    if snapshot.current_player == opponent and snapshot.edges:
        opp_best_collapse = _best_immediate_collapse_value(snapshot, opponent)
        if opp_best_collapse is not None and opp_best_collapse >= 50.0:
            score -= 0.65 * opp_best_collapse

    return score


def _best_immediate_collapse_value(snapshot: QuantumGameSnapshot, player: str) -> float | None:
    """Return max expected collapse value if `player` has an immediate cycle-closing move."""
    best: float | None = None
    for a, b in get_legal_quantum_moves(snapshot):
        if snapshot.graph.has_edge(a, b) or nx.has_path(snapshot.graph, a, b):
            collapsed, branches = simulate_move_outcomes(snapshot, a, b, player=player)
            if collapsed:
                val = 0.0
                for br in branches:
                    w = check_classical_winner(br.board)
                    if w == player:
                        val += 50.0
                    elif w is not None and w != "DRAW":
                        val -= 50.0
                if best is None or val > best:
                    best = val
    return best


def evaluate_candidate_move(
    snapshot: QuantumGameSnapshot,
    cell_a: int,
    cell_b: int,
    ai_player: str,
) -> dict[str, Any]:
    """Evaluate one legal candidate move (cell_a, cell_b) using exact quantum collapse branches."""
    opponent = "O" if ai_player == "X" else "X"
    triggers_collapse, branches = simulate_move_outcomes(
        snapshot,
        cell_a,
        cell_b,
        player=ai_player,
    )

    if triggers_collapse:
        branch_scores: list[float] = []
        win_branches = 0
        loss_branches = 0
        for br in branches:
            w = check_classical_winner(br.board)
            if w == ai_player:
                win_branches += 1
            elif w == opponent:
                loss_branches += 1
            branch_scores.append(evaluate_board_heuristic(br, ai_player))

        expected_value = sum(branch_scores) / len(branch_scores)
        win_prob = win_branches / len(branches)
        loss_prob = loss_branches / len(branches)

        reasons: list[str] = []
        if win_prob == 1.0:
            reasons.append("Closes an entanglement loop that guarantees a classical 3-in-a-row win in both collapse outcomes.")
        elif win_prob > 0.0:
            reasons.append(f"Triggers loop collapse with a {int(win_prob * 100)}% probability of immediate victory.")
        else:
            reasons.append("Triggers a cycle collapse, locking entangled cells into classical marks.")

        if loss_prob > 0.0:
            reasons.append(f"Caution: {int(loss_prob * 100)}% collapse branch could complete an opponent line.")
    else:
        br = branches[0]
        expected_value = evaluate_board_heuristic(br, ai_player)
        win_prob = 0.0
        reasons = []

        # Inspect winning-line threats & blocking power
        for line in WINNING_LINES:
            if cell_a in line and cell_b in line:
                if all(snapshot.board[c] != opponent for c in line):
                    reasons.append(f"Entangles two cells along open winning line {list(line)}.")
                    break

        opp_classical_threats = [
            line
            for line in WINNING_LINES
            if sum(1 for c in line if snapshot.board[c] == opponent) == 2
            and sum(1 for c in line if snapshot.board[c] is None) == 1
        ]
        for line in opp_classical_threats:
            if cell_a in line or cell_b in line:
                reasons.append(f"Contests opponent's 2-in-a-row threat on line {list(line)}.")
                expected_value += 8.0
                break

        if not reasons:
            if cell_a == CENTER_CELL or cell_b == CENTER_CELL:
                reasons.append("Claims center control (Cell 4) in quantum superposition.")
            else:
                reasons.append(f"Expands quantum entanglement across Cells {cell_a} and {cell_b}.")

    return {
        "cell_a": cell_a,
        "cell_b": cell_b,
        "expected_value": float(expected_value),
        "win_probability": float(win_prob),
        "triggers_collapse": triggers_collapse,
        "collapse_branches_evaluated": len(branches) if triggers_collapse else 0,
        "reasons": reasons,
        "resulting_branches": branches,
    }
