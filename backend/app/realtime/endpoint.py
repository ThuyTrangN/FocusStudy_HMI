from uuid import uuid4
from fastapi import APIRouter, WebSocket
from ..core.errors import error_body

router = APIRouter()

@router.websocket("/sessions/{sid}/stream")
async def stream(socket: WebSocket, sid: str):
    if socket.headers.get("origin") not in socket.app.state.settings.origins:
        await socket.close(code=1008)
        return
    await socket.accept()
    try:
        await socket.send_json({"type": "error", **error_body("NOT_IMPLEMENTED",
            "Realtime pipeline chưa triển khai.", {}, str(uuid4()))})
    finally:
        await socket.close(code=1000)
