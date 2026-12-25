"""Deterministic Classical Tic-Tac-Toe engine and AI opponent helpers."""

from __future__ import annotations

from typing import Any

from quantum_engine import WINNING_LINES


class ClassicalTicTacToeEngine:
    """Standard deterministic 3x3 Classical Tic-Tac-Toe game engine (no quantum state)."""

    NUM_CELLS = 9

    def __init__(
        self,
        replay_service: Any = None,
        game_id: str | None = None,
        opponent: str = "human",
        difficulty: str = "intermediate",
    ) -> None:
        self.replay_service = replay_service
        self.game_id = game_id
        self._opponent = opponent
        self._difficulty = difficulty
        self.reset()

    def reset(self) -> None:
        """Reset the classical 3x3 board, turn, winner, and event history."""
        self.board: list[str | None] = [None] * self.NUM_CELLS
        self.current_player: str = "X"
        self.move_count: int = 0
        self.winner: str | None = None
        self.winning_line: list[int] | None = None
        self.last_event: str = "New classical game started. Player X's turn."
        self.event_log: list[dict[str, Any]] = [
            {
                "id": 0,
                "type": "info",
                "message": "New classical game started. Player X goes first (1 deterministic cell per turn).",
            }
        ]
        if self.replay_service is not None and self.game_id is not None:
            self.replay_service.initialize_game(
                game_id=self.game_id,
                engine=self,
                mode="classical",
                opponent=self._opponent,
                difficulty=self._difficulty,
            )

    def check_winner(self) -> str | None:
        """Check rows, columns, and diagonals for a classical win or full-board draw."""
        for line in WINNING_LINES:
            a, b, c = line
            if self.board[a] is not None and self.board[a] == self.board[b] == self.board[c]:
                self.winner = self.board[a]
                self.winning_line = [a, b, c]
                return self.winner

        if all(cell is not None for cell in self.board):
            self.winner = "DRAW"
            self.winning_line = None
            return self.winner

        self.winner = None
        self.winning_line = None
        return None

    def make_move(self, cell: int) -> dict[str, Any]:
        """Place a deterministic classical mark ('X' or 'O') on a single empty cell."""
        if self.winner is not None:
            raise ValueError(f"Game is already over (result: {self.winner}).")
        if not (0 <= cell < self.NUM_CELLS):
            raise ValueError("Cell index must be between 0 and 8.")
        if self.board[cell] is not None:
            raise ValueError(f"Cell {cell} is already occupied.")

        player = self.current_player
        self.board[cell] = player
        self.move_count += 1

        if self.replay_service is not None and self.game_id is not None:
            self.replay_service.record_move_selection(
                game_id=self.game_id,
                engine=self,
                player=player,
                move_id=self.move_count,
                cell=cell,
                mode="classical",
            )

        move_msg = f"Move #{self.move_count}: Player {player} placed classical {player} on Cell {cell}."
        self.event_log.append(
            {
                "id": len(self.event_log),
                "type": "move",
                "player": player,
                "move_id": self.move_count,
                "message": move_msg,
            }
        )

        event_parts = [move_msg]
        winner = self.check_winner()
        if winner == "DRAW":
            event_parts.append("Game ended in a DRAW.")
            self.event_log.append(
                {
                    "id": len(self.event_log),
                    "type": "draw",
                    "message": "Classical game ended in a draw.",
                }
            )
            if self.replay_service is not None and self.game_id is not None:
                self.replay_service.record_game_outcome(
                    game_id=self.game_id,
                    engine=self,
                    move_id=self.move_count,
                    winner="DRAW",
                    winning_line=None,
                    mode="classical",
                )
        elif winner in ("X", "O"):
            line_str = ", ".join(map(str, self.winning_line or []))
            event_parts.append(f"Player {winner} wins!")
            self.event_log.append(
                {
                    "id": len(self.event_log),
                    "type": "win",
                    "player": winner,
                    "message": f"Player {winner} wins on classical line ({line_str})!",
                }
            )
            if self.replay_service is not None and self.game_id is not None:
                self.replay_service.record_game_outcome(
                    game_id=self.game_id,
                    engine=self,
                    move_id=self.move_count,
                    winner=winner,
                    winning_line=self.winning_line,
                    mode="classical",
                )
        else:
            self.current_player = "O" if player == "X" else "X"
            if self.replay_service is not None and self.game_id is not None:
                self.replay_service.record_player_turn(
                    game_id=self.game_id,
                    engine=self,
                    player=self.current_player,
                    move_id=self.move_count,
                    previous_player=player,
                    mode="classical",
                )

        self.last_event = " ".join(event_parts)
        return self.get_state()

    def choose_ai_move(self, ai_player: str = "O") -> int:
        """Select an optimal classical move using Minimax search."""
        if self.winner is not None:
            raise ValueError("Game is already over.")

        human_player = "O" if ai_player == "X" else "X"

        def evaluate(board: list[str | None], depth: int) -> int | None:
            for a, b, c in WINNING_LINES:
                if board[a] is not None and board[a] == board[b] == board[c]:
                    return (10 - depth) if board[a] == ai_player else (depth - 10)
            if all(cell is not None for cell in board):
                return 0
            return None

        def minimax(board: list[str | None], depth: int, is_maximizing: bool) -> int:
            score = evaluate(board, depth)
            if score is not None:
                return score

            if is_maximizing:
                best = -100
                for idx in range(self.NUM_CELLS):
                    if board[idx] is None:
                        board[idx] = ai_player
                        best = max(best, minimax(board, depth + 1, False))
                        board[idx] = None
                return best

            best = 100
            for idx in range(self.NUM_CELLS):
                if board[idx] is None:
                    board[idx] = human_player
                    best = min(best, minimax(board, depth + 1, True))
                    board[idx] = None
            return best

        board_copy = list(self.board)
        best_score = -100
        best_move = next(i for i, c in enumerate(board_copy) if c is None)

        # Prefer center if board is empty for instant optimal opening
        if self.move_count == 0 and board_copy[4] is None:
            return 4

        for idx in range(self.NUM_CELLS):
            if board_copy[idx] is None:
                board_copy[idx] = ai_player
                move_val = minimax(board_copy, 0, False)
                board_copy[idx] = None
                if move_val > best_score:
                    best_score = move_val
                    best_move = idx

        return best_move

    def get_state(self) -> dict[str, Any]:
        """Return serialized state aligned with the common frontend response schema."""
        return {
            "mode": "classical",
            "classical_marks": list(self.board),
            "quantum_marks": [[] for _ in range(self.NUM_CELLS)],
            "graph": {
                "nodes": [
                    {"id": idx, "classical_mark": self.board[idx]}
                    for idx in range(self.NUM_CELLS)
                ],
                "edges": [],
            },
            "current_player": self.current_player,
            "winner": self.winner,
            "winning_line": self.winning_line,
            "game_over": self.winner is not None,
            "move_count": self.move_count,
            "last_event": self.last_event,
            "event_log": list(self.event_log),
            "last_collapse": None,
            "measurement_results": [],
        }
