"""Real-time WebSocket room connection manager for multi-user chat sync."""

from __future__ import annotations

from typing import Any

from fastapi import WebSocket


class RoomConnectionManager:
    """Tracks connected WebSocket clients per room_key and broadcasts room updates."""

    def __init__(self) -> None:
        self._rooms: dict[str, dict[WebSocket, str]] = {}

    async def connect(self, room_key: str, websocket: WebSocket, user_name: str) -> None:
        await websocket.accept()
        peers = self._rooms.setdefault(room_key, {})
        peers[websocket] = user_name

    def disconnect(self, room_key: str, websocket: WebSocket) -> None:
        peers = self._rooms.get(room_key)
        if not peers:
            return
        peers.pop(websocket, None)
        if not peers:
            self._rooms.pop(room_key, None)

    def online_users(self, room_key: str) -> list[str]:
        peers = self._rooms.get(room_key, {})
        seen: list[str] = []
        for name in peers.values():
            if name not in seen:
                seen.append(name)
        return seen

    def online_count(self, room_key: str) -> int:
        return len(self._rooms.get(room_key, {}))

    async def broadcast(self, room_key: str, payload: dict[str, Any]) -> None:
        peers = list(self._rooms.get(room_key, {}).keys())
        stale: list[WebSocket] = []
        for ws in peers:
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect(room_key, ws)

    async def broadcast_presence(self, room_key: str) -> None:
        await self.broadcast(
            room_key,
            {
                "type": "presence",
                "room_key": room_key,
                "online_count": self.online_count(room_key),
                "online_users": self.online_users(room_key),
            },
        )
