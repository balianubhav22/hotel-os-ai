from __future__ import annotations

import asyncio
import json
from typing import Any, Dict, Set

from fastapi import WebSocket


class ConnectionManager:
    """In-process WebSocket pub/sub hub (bridges cleanly to Redis pub/sub when deployed)."""

    def __init__(self):
        self._channels: Dict[str, Set[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, channel: str = "global") -> None:
        await websocket.accept()
        self._channels.setdefault(channel, set()).add(websocket)

    def disconnect(self, websocket: WebSocket, channel: str = "global") -> None:
        if channel in self._channels:
            self._channels[channel].discard(websocket)
            if not self._channels[channel]:
                del self._channels[channel]

    async def broadcast(self, event_type: str, payload: Dict[str, Any], channel: str = "global") -> None:
        message = json.dumps({"event": event_type, "channel": channel, "data": payload}, default=str)
        targets = set(self._channels.get(channel, set()))
        if channel != "global":
            targets |= set(self._channels.get("global", set()))
        stale: list[tuple[str, WebSocket]] = []
        for ws in targets:
            try:
                await ws.send_text(message)
            except Exception:
                for ch, sockets in self._channels.items():
                    if ws in sockets:
                        stale.append((ch, ws))
        for ch, ws in stale:
            self.disconnect(ws, ch)

    def broadcast_sync(self, event_type: str, payload: Dict[str, Any], channel: str = "global") -> None:
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.broadcast(event_type, payload, channel))
        except RuntimeError:
            pass


ws_manager = ConnectionManager()
