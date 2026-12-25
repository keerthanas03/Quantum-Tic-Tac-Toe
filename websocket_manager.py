"""WebSocket connection registry and room broadcast manager."""

from __future__ import annotations

import asyncio
import threading
from typing import Any

from fastapi import WebSocket
from fastapi.encoders import jsonable_encoder


class WebSocketManager:
    """Manages active WebSocket connections per (room_code, player_symbol)."""

    def __init__(self) -> None:
        # room_code -> { "X": (WebSocket, AbstractEventLoop), "O": (...) }
        self._connections: dict[
            str, dict[str, tuple[WebSocket, asyncio.AbstractEventLoop]]
        ] = {}
        self._lock = threading.RLock()

    async def connect(self, room_code: str, symbol: str, websocket: WebSocket) -> None:
        """Accept and register a player's WebSocket, closing any stale prior socket."""
        await websocket.accept()
        loop = asyncio.get_running_loop()
        previous: tuple[WebSocket, asyncio.AbstractEventLoop] | None = None

        with self._lock:
            room_conns = self._connections.setdefault(room_code, {})
            previous = room_conns.get(symbol)
            room_conns[symbol] = (websocket, loop)

        if previous is not None and previous[0] is not websocket:
            prev_ws, prev_loop = previous
            try:
                if prev_loop is loop:
                    await prev_ws.close(code=1000, reason="Superseded by new connection.")
                elif not prev_loop.is_closed():
                    asyncio.run_coroutine_threadsafe(
                        prev_ws.close(code=1000, reason="Superseded by new connection."),
                        prev_loop,
                    )
            except Exception:
                pass

    async def disconnect(self, room_code: str, symbol: str, websocket: WebSocket) -> bool:
        """Unregister websocket only if it is still the active socket for that player."""
        with self._lock:
            room_conns = self._connections.get(room_code)
            if not room_conns:
                return False
            entry = room_conns.get(symbol)
            if entry is None or entry[0] is not websocket:
                return False
            del room_conns[symbol]
            if not room_conns:
                del self._connections[room_code]
            return True

    async def send_personal(self, websocket: WebSocket, payload: dict[str, Any]) -> None:
        """Send a JSON-serializable payload to a single WebSocket client."""
        await websocket.send_json(jsonable_encoder(payload))

    async def _send_on_socket_loop(
        self,
        ws: WebSocket,
        target_loop: asyncio.AbstractEventLoop,
        encoded_payload: Any,
    ) -> None:
        current_loop = asyncio.get_running_loop()
        if target_loop is current_loop:
            await ws.send_json(encoded_payload)
        elif target_loop.is_closed():
            raise RuntimeError("Target WebSocket event loop is closed.")
        else:
            future = asyncio.run_coroutine_threadsafe(
                ws.send_json(encoded_payload), target_loop
            )
            await asyncio.wrap_future(future)

    async def broadcast_room(self, room_code: str, payload: dict[str, Any]) -> None:
        """Broadcast synchronized room payload to all connected players in `room_code`."""
        encoded = jsonable_encoder(payload)
        with self._lock:
            targets = list(self._connections.get(room_code, {}).items())

        stale: list[tuple[str, WebSocket]] = []
        for symbol, (ws, target_loop) in targets:
            try:
                await self._send_on_socket_loop(ws, target_loop, encoded)
            except Exception:
                stale.append((symbol, ws))

        for symbol, ws in stale:
            await self.disconnect(room_code, symbol, ws)
