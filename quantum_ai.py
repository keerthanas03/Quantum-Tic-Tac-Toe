"""Quantum Tic-Tac-Toe AI opponent using Expectimax and Monte Carlo quantum rollouts."""

from __future__ import annotations

import random
import time
from typing import Any, Literal

from quantum_engine import QuantumTicTacToeEngine
from strategy_evaluator import (
    QuantumGameSnapshot,
    check_classical_winner,
    evaluate_board_heuristic,
    evaluate_candidate_move,
    get_legal_quantum_moves,
    simulate_move_outcomes,
)

AIDifficulty = Literal["beginner", "intermediate", "advanced"]

# Strict performance guardrails to keep API responses fast
MAX_ADVANCED_CANDIDATES = 6
ROLLOUTS_PER_CANDIDATE = 6
MAX_ROLLOUT_DEPTH = 4
ADVANCED_TIME_BUDGET_MS = 350.0


class QuantumAI:
    """Evaluates legal Quantum Tic-Tac-Toe moves strictly from observable game state."""

    def __init__(
        self,
        difficulty: AIDifficulty = "intermediate",
        seed: int | None = 42,
    ) -> None:
        normalized = difficulty.strip().lower()
        if normalized not in ("beginner", "intermediate", "advanced"):
            raise ValueError(
                f"Unsupported AI difficulty '{difficulty}'. Choose beginner, intermediate, or advanced."
            )
        self.difficulty: AIDifficulty = normalized  # type: ignore[assignment]
        self.seed = seed

    def select_move(self, engine: QuantumTicTacToeEngine) -> dict[str, Any]:
        """Choose a legal (cell_a, cell_b) move and return a structured explanation."""
        # Build snapshot strictly from public observable board & entanglement graph.
        snapshot = QuantumGameSnapshot.from_engine(engine)
        return self.select_move_from_snapshot(snapshot)

    def select_move_from_snapshot(self, snapshot: QuantumGameSnapshot) -> dict[str, Any]:
        """Evaluate legal candidate pairs on a public QuantumGameSnapshot."""
        t0 = time.perf_counter()
        legal_moves = get_legal_quantum_moves(snapshot)
        if not legal_moves:
            raise ValueError("No legal quantum moves remain on the board.")

        ai_player = snapshot.current_player
        rng = random.Random(
            (self.seed + snapshot.move_count * 101) if self.seed is not None else None
        )

        evaluated = [
            evaluate_candidate_move(snapshot, a, b, ai_player)
            for a, b in legal_moves
        ]
        evaluated.sort(
            key=lambda item: (
                item["win_probability"],
                item["expected_value"],
                -item["cell_a"],
                -item["cell_b"],
            ),
            reverse=True,
        )

        rollouts_run = 0

        if self.difficulty == "beginner":
            chosen, reason_note = self._select_beginner(evaluated, rng)
        elif self.difficulty == "intermediate":
            chosen, reason_note = self._select_intermediate(evaluated, snapshot, ai_player)
        else:
            chosen, rollouts_run, reason_note = self._select_advanced(
                evaluated,
                snapshot,
                ai_player,
                rng,
                t0,
            )

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        reasons = list(chosen["reasons"])
        if reason_note:
            reasons.append(reason_note)

        top_candidates = [
            {
                "cell_a": c["cell_a"],
                "cell_b": c["cell_b"],
                "expected_value": round(c["expected_value"], 3),
                "win_probability": round(c["win_probability"], 3),
                "triggers_collapse": c["triggers_collapse"],
            }
            for c in evaluated[:3]
        ]

        summary = (
            f"{self.difficulty.capitalize()} AI chose ({chosen['cell_a']}, {chosen['cell_b']}) "
            f"[EV={chosen['expected_value']:.1f}, win_prob={chosen['win_probability']*100:.0f}%]: "
            f"{reasons[0]}"
        )

        return {
            "player": ai_player,
            "cell_a": chosen["cell_a"],
            "cell_b": chosen["cell_b"],
            "explanation": {
                "difficulty": self.difficulty,
                "selected_move": {"cell_a": chosen["cell_a"], "cell_b": chosen["cell_b"]},
                "expected_value": round(chosen["expected_value"], 3),
                "win_probability": round(chosen["win_probability"], 3),
                "triggers_collapse": chosen["triggers_collapse"],
                "collapse_branches_evaluated": chosen["collapse_branches_evaluated"],
                "candidates_evaluated": len(evaluated),
                "rollouts_run": rollouts_run,
                "evaluation_time_ms": round(elapsed_ms, 2),
                "seed": self.seed,
                "reasons": reasons,
                "summary": summary,
                "top_candidates": top_candidates,
            },
        }

    def _select_beginner(
        self,
        evaluated: list[dict[str, Any]],
        rng: random.Random,
    ) -> tuple[dict[str, Any], str]:
        """Beginner: takes obvious guaranteed wins, otherwise samples from top half with noise."""
        if evaluated[0]["win_probability"] >= 0.99:
            return evaluated[0], "Found a guaranteed winning collapse."

        pool_size = max(1, min(len(evaluated), max(4, len(evaluated) // 2)))
        pool = evaluated[:pool_size]
        # Bias mildly toward higher-scored moves while leaving room for beginner inaccuracies
        weights = [max(1.0, (pool_size - idx) ** 1.2) for idx in range(pool_size)]
        chosen = rng.choices(pool, weights=weights, k=1)[0]
        return chosen, "Evaluated candidate pairs with lightweight beginner heuristics."

    def _select_intermediate(
        self,
        evaluated: list[dict[str, Any]],
        snapshot: QuantumGameSnapshot,
        ai_player: str,
    ) -> tuple[dict[str, Any], str]:
        """Intermediate: 1-ply Expectimax considering opponent's best immediate collapse reply."""
        if evaluated[0]["win_probability"] >= 0.99:
            return evaluated[0], "Selected guaranteed winning cycle collapse."

        opponent = "O" if ai_player == "X" else "X"
        top_slice = evaluated[: min(16, len(evaluated))]

        for cand in top_slice:
            branches: list[QuantumGameSnapshot] = cand["resulting_branches"]
            branch_expectimax: list[float] = []

            for br in branches:
                w = check_classical_winner(br.board)
                if w is not None:
                    branch_expectimax.append(evaluate_board_heuristic(br, ai_player))
                    continue

                opp_moves = get_legal_quantum_moves(br)
                if not opp_moves:
                    branch_expectimax.append(evaluate_board_heuristic(br, ai_player))
                    continue

                # Check opponent's best counter-move (prioritizing cycle-closing threats)
                worst_for_ai = evaluate_board_heuristic(br, ai_player)
                for oa, ob in opp_moves[:12]:
                    opp_eval = evaluate_candidate_move(br, oa, ob, opponent)
                    # Convert opponent advantage into AI score
                    ai_after_opp = -opp_eval["expected_value"]
                    if ai_after_opp < worst_for_ai:
                        worst_for_ai = ai_after_opp
                branch_expectimax.append(worst_for_ai)

            cand["expected_value"] = 0.4 * cand["expected_value"] + 0.6 * (
                sum(branch_expectimax) / len(branch_expectimax)
            )

        evaluated.sort(
            key=lambda item: (
                item["win_probability"],
                item["expected_value"],
                -item["cell_a"],
                -item["cell_b"],
            ),
            reverse=True,
        )
        return evaluated[0], "Ranked via 1-ply Expectimax over collapse branches and opponent counter-threats."

    def _select_advanced(
        self,
        evaluated: list[dict[str, Any]],
        snapshot: QuantumGameSnapshot,
        ai_player: str,
        rng: random.Random,
        start_time: float,
    ) -> tuple[dict[str, Any], int, str]:
        """Advanced: Expectimax + seeded Monte Carlo rollouts under time and candidate caps."""
        if evaluated[0]["win_probability"] >= 0.99:
            return evaluated[0], 0, "Selected guaranteed 100% winning cycle collapse."

        candidates = evaluated[: min(MAX_ADVANCED_CANDIDATES, len(evaluated))]
        total_rollouts = 0
        # Enforce wall-clock early cutoff only for unseeded runs so seeded runs stay 100% deterministic.
        enforce_wall_clock = self.seed is None

        for cand in candidates:
            if enforce_wall_clock:
                elapsed_ms = (time.perf_counter() - start_time) * 1000.0
                if elapsed_ms >= ADVANCED_TIME_BUDGET_MS:
                    break

            branches: list[QuantumGameSnapshot] = cand["resulting_branches"]
            wins = 0.0
            rollout_scores: list[float] = []
            num_branches = len(branches)

            for r_idx in range(ROLLOUTS_PER_CANDIDATE):
                if (
                    enforce_wall_clock
                    and ((time.perf_counter() - start_time) * 1000.0) >= ADVANCED_TIME_BUDGET_MS
                ):
                    break
                start_branch = branches[r_idx % num_branches]
                terminal_score, won = self._run_single_rollout(start_branch, ai_player, rng)
                rollout_scores.append(terminal_score)
                wins += won
                total_rollouts += 1

            if rollout_scores:
                mc_ev = sum(rollout_scores) / len(rollout_scores)
                mc_win_rate = wins / len(rollout_scores)
                cand["expected_value"] = 0.35 * cand["expected_value"] + 0.65 * mc_ev
                if not cand["triggers_collapse"]:
                    cand["win_probability"] = mc_win_rate
                else:
                    cand["win_probability"] = 0.5 * cand["win_probability"] + 0.5 * mc_win_rate

        candidates.sort(
            key=lambda item: (
                item["expected_value"],
                item["win_probability"],
                -item["cell_a"],
                -item["cell_b"],
            ),
            reverse=True,
        )
        # Keep evaluated list ordered consistently so top_candidates reflects advanced ranking
        evaluated[: len(candidates)] = candidates
        return (
            candidates[0],
            total_rollouts,
            f"Selected via Expectimax + {total_rollouts} Monte Carlo quantum rollouts.",
        )

    def _run_single_rollout(
        self,
        start_snapshot: QuantumGameSnapshot,
        ai_player: str,
        rng: random.Random,
    ) -> tuple[float, float]:
        """Simulate one random-collapse rollout from start_snapshot up to MAX_ROLLOUT_DEPTH."""
        sim = start_snapshot.clone()
        opponent = "O" if ai_player == "X" else "X"

        for _ in range(MAX_ROLLOUT_DEPTH):
            w = check_classical_winner(sim.board)
            if w == ai_player:
                return 100.0, 1.0
            if w == opponent:
                return -100.0, 0.0
            if w == "DRAW":
                return 0.0, 0.5

            legal = get_legal_quantum_moves(sim)
            if not legal:
                break

            # Sample a fast subset of legal moves to guide the rollout semi-intelligently
            sample_k = min(3, len(legal))
            sampled_moves = rng.sample(legal, k=sample_k)
            mover = sim.current_player
            best_move = max(
                sampled_moves,
                key=lambda mv: evaluate_candidate_move(sim, mv[0], mv[1], mover)["expected_value"],
            )
            _, next_branches = simulate_move_outcomes(sim, best_move[0], best_move[1], player=mover)
            sim = rng.choice(next_branches)

        final_w = check_classical_winner(sim.board)
        if final_w == ai_player:
            return 100.0, 1.0
        if final_w == opponent:
            return -100.0, 0.0
        if final_w == "DRAW":
            return 0.0, 0.5
        return evaluate_board_heuristic(sim, ai_player), 0.5
