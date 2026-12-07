"""FocusStudy Realtime Connection Manager.

Ensures at most one active controlling WebSocket stream per study session,
invalidating previous connections upon client reconnect.
"""

import asyncio
from uuid import UUID
from fastapi import WebSocket


class ConnectionManager:
    """Manages active WebSocket connections per study session."""

    def __init__(self):
        # Maps session_id (str) -> (stream_id (UUID), WebSocket)
        self._active_connections: dict[str, tuple[UUID, WebSocket]] = {}
        self._lock = asyncio.Lock()

    async def register(self, session_id: str, stream_id: UUID, websocket: WebSocket) -> None:
        """Register a new stream. Invalidate and close previous stream for this session."""
        async with self._lock:
            existing = self._active_connections.get(session_id)
            # Invalidate the old stream before awaiting its transport close.
            self._active_connections[session_id] = (stream_id, websocket)
            if existing:
                old_stream_id, old_socket = existing
                try:
                    # Close previous socket with normal closure or reconnect signal
                    await old_socket.close(code=1000, reason="Reconnected from another stream.")
                except Exception:
                    pass
            self._active_connections[session_id] = (stream_id, websocket)

    async def unregister(self, session_id: str, stream_id: UUID) -> None:
        """Remove active stream on disconnect if stream_id matches."""
        async with self._lock:
            existing = self._active_connections.get(session_id)
            if existing and existing[0] == stream_id:
                del self._active_connections[session_id]

    async def send_json(self, session_id: str, data: dict) -> bool:
        """Send JSON payload to active stream for session."""
        existing = self._active_connections.get(session_id)
        if existing:
            _, socket = existing
            try:
                await socket.send_json(data)
                return True
            except Exception:
                return False
        return False

    def is_current(self, session_id: str, stream_id: UUID) -> bool:
        current = self._active_connections.get(session_id)
        return current is not None and current[0] == stream_id

    def is_connected(self, session_id: str) -> bool:
        """Check if an active WebSocket stream is open for session."""
        return session_id in self._active_connections


# Global singleton manager instance
manager = ConnectionManager()
