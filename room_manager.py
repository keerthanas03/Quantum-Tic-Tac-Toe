"""Private multiplayer room management with token-based authentication."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import secrets
import threading
from typing import Any, Literal

from analytics_service import AnalyticsService, normalize_player_id
from backend.game_manager import GameMode, GameSession
from replay_service import ReplayService

ROOM_CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
ROOM_CODE_LENGTH = 6


class RoomNotFoundError(KeyError):
    """Raised when a room code does not exist."""


class RoomFullError(ValueError):
    """Raised when a third user attempts to join a 2-player room."""


class UnauthorizedRoomAccessError(PermissionError):
    """Raised when a player token is missing, invalid, or belongs to another room."""


class OutOfTurnError(ValueError):
    """Raised when a player attempts to move out of turn."""


class RoomStateError(ValueError):
    """Raised for invalid room actions (e.g., moving before opponent joins)."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _generate_room_code() -> str:
    return "".join(secrets.choice(ROOM_CODE_ALPHABET) for _ in range(ROOM_CODE_LENGTH))


@dataclass
class PlayerSlot:
    """Represents one authenticated player ('X' or 'O') in a private room."""

    symbol: Literal["X", "O"]
    player_name: str
    player_id: str = "default"
    token: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    connected: bool = False
    last_seen: datetime = field(default_factory=_utc_now)

    def public_info(self) -> dict[str, Any]:
        """Return safe presence info without exposing the secret player token."""
        return {
            "symbol": self.symbol,
            "player_name": self.player_name,
            "connected": self.connected,
            "last_seen": self.last_seen,
        }


@dataclass
class GameRoom:
    """Isolated 2-player private room holding its own independent GameSession."""

    room_code: str
    mode: GameMode = "quantum"
    replay_service: ReplayService | None = None
    analytics_service: AnalyticsService | None = None
    round_number: int = 1
    session: GameSession = field(init=False)
    players: dict[str, PlayerSlot] = field(default_factory=dict)
    rematch_votes: set[str] = field(default_factory=set)
    created_at: datetime = field(default_factory=_utc_now)
    lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    def __post_init__(self) -> None:
        self.session = GameSession(
            game_id=f"room-{self.room_code}",
            mode=self.mode,
            opponent="human",
            is_multiplayer=True,
            replay_service=self.replay_service,
            analytics_service=self.analytics_service,
        )

    def _sync_room_analytics(self) -> None:
        """Persist isolated per-player multiplayer match analytics without duplicate counting."""
        if self.analytics_service is None:
            return
        slot_x = self.players.get("X")
        slot_o = self.players.get("O")
        if slot_x is None:
            return

        engine = self.session.engine
        meas_count = len(getattr(engine, "measurement_results", []))

        targets = [slot_x]
        if slot_o is not None and slot_o.player_id != slot_x.player_id:
            targets.append(slot_o)

        for slot in targets:
            self.analytics_service.record_game_state(
                match_uid=f"room:{self.room_code}:r{self.round_number}:{slot.symbol}",
                game_id=self.session.game_id,
                player_id=slot.player_id,
                mode=self.mode,
                opponent="human",
                is_multiplayer=True,
                player_symbol=slot.symbol,
                move_count=engine.move_count,
                winner=engine.winner,
                measurement_results_count=meas_count,
                created_at=self.created_at,
            )

    def authenticate(self, token: str | None) -> PlayerSlot:
        """Verify token against this room's player slots."""
        if not token:
            raise UnauthorizedRoomAccessError("Missing player authentication token.")
        with self.lock:
            for slot in self.players.values():
                if secrets.compare_digest(slot.token, token):
                    return slot
        raise UnauthorizedRoomAccessError("Invalid or unauthorized token for this room.")

    def set_presence(self, symbol: str, connected: bool) -> dict[str, Any]:
        """Update connection status for a player and return full room snapshot."""
        with self.lock:
            slot = self.players.get(symbol)
            if slot is not None:
                slot.connected = connected
                slot.last_seen = _utc_now()
            return self.snapshot()

    def join_opponent(
        self,
        player_name: str | None = None,
        player_id: str | None = None,
    ) -> PlayerSlot:
        """Assign Player O to the room if still open."""
        with self.lock:
            if "O" in self.players:
                raise RoomFullError(f"Room '{self.room_code}' already has two players.")
            clean_name = (player_name or "").strip()[:32] or "Player O"
            slot_o = PlayerSlot(
                symbol="O",
                player_name=clean_name,
                player_id=normalize_player_id(player_id),
            )
            self.players["O"] = slot_o
            return slot_o

    def submit_move(
        self,
        token: str,
        cell: int | None = None,
        cell_a: int | None = None,
        cell_b: int | None = None,
        expected_move_count: int | None = None,
    ) -> dict[str, Any]:
        """Server-authoritative turn, presence, and move validation."""
        with self.lock:
            slot = self.authenticate(token)
            if "O" not in self.players:
                raise RoomStateError("Waiting for opponent to join before making moves.")

            engine = self.session.engine
            if expected_move_count is not None and expected_move_count != engine.move_count:
                raise RoomStateError(
                    "Duplicate or stale move rejected (board state already advanced)."
                )

            if slot.symbol != engine.current_player:
                raise OutOfTurnError(
                    f"Out of turn: it is currently Player {engine.current_player}'s turn."
                )

            self.session.make_move(cell=cell, cell_a=cell_a, cell_b=cell_b)
            slot.last_seen = _utc_now()
            self._sync_room_analytics()
            return self.snapshot()

    def request_rematch(self, token: str) -> tuple[bool, dict[str, Any]]:
        """Record a player's rematch vote; resets the session once both players agree."""
        with self.lock:
            slot = self.authenticate(token)
            if "O" not in self.players:
                raise RoomStateError("Cannot start a rematch before an opponent has joined.")
            if self.session.engine.winner is None:
                raise RoomStateError("Rematch is available once the current game has finished.")

            self.rematch_votes.add(slot.symbol)
            restarted = False
            if self.rematch_votes == {"X", "O"}:
                self.session.reset()
                self.round_number += 1
                self.rematch_votes.clear()
                restarted = True

            return restarted, self.snapshot()

    def room_info(self) -> dict[str, Any]:
        """Return safe room metadata and player presence (no secret tokens)."""
        with self.lock:
            has_opponent = "O" in self.players
            both_connected = (
                has_opponent
                and self.players["X"].connected
                and self.players["O"].connected
            )
            if not has_opponent:
                status = "waiting_for_opponent"
            elif self.session.engine.winner is not None:
                status = "finished"
            elif both_connected:
                status = "active"
            else:
                status = "player_disconnected"

            return {
                "room_code": self.room_code,
                "mode": self.mode,
                "status": status,
                "has_opponent": has_opponent,
                "players": {
                    sym: slot.public_info() for sym, slot in self.players.items()
                },
                "rematch_votes": sorted(self.rematch_votes),
                "created_at": self.created_at,
            }

    def snapshot(self) -> dict[str, Any]:
        """Return synchronized room metadata + authoritative server game_state."""
        with self.lock:
            return {
                "room": self.room_info(),
                "game_state": self.session.get_state(),
            }


class RoomManager:
    """Thread-safe registry for private multiplayer rooms."""

    def __init__(
        self,
        replay_service: ReplayService | None = None,
        analytics_service: AnalyticsService | None = None,
    ) -> None:
        self._rooms: dict[str, GameRoom] = {}
        self.replay_service = replay_service or ReplayService()
        self.analytics_service = analytics_service
        self._lock = threading.RLock()

    def create_room(
        self,
        mode: GameMode = "quantum",
        player_name: str | None = None,
        player_id: str | None = None,
    ) -> tuple[GameRoom, PlayerSlot]:
        """Create a private room with a unique room code and Player X slot."""
        with self._lock:
            room_code = _generate_room_code()
            while room_code in self._rooms:
                room_code = _generate_room_code()

            room = GameRoom(
                room_code=room_code,
                mode=mode,
                replay_service=self.replay_service,
                analytics_service=self.analytics_service,
            )
            clean_name = (player_name or "").strip()[:32] or "Player X"
            slot_x = PlayerSlot(
                symbol="X",
                player_name=clean_name,
                player_id=normalize_player_id(player_id),
            )
            room.players["X"] = slot_x
            self._rooms[room_code] = room
            return room, slot_x

    def get_room(self, room_code: str) -> GameRoom:
        """Retrieve a room by normalized code or raise RoomNotFoundError."""
        normalized = room_code.strip().upper()
        with self._lock:
            room = self._rooms.get(normalized)
            if room is None:
                raise RoomNotFoundError(f"Room '{normalized}' was not found.")
            return room

    def join_room(
        self,
        room_code: str,
        player_name: str | None = None,
        player_id: str | None = None,
    ) -> tuple[GameRoom, PlayerSlot]:
        """Join an existing private room as Player O."""
        room = self.get_room(room_code)
        slot_o = room.join_opponent(player_name=player_name, player_id=player_id)
        return room, slot_o

    def count_rooms(self) -> int:
        with self._lock:
            return len(self._rooms)
