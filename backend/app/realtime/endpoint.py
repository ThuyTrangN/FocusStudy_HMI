"""FocusStudy Realtime WebSocket Endpoint.

Handles /sessions/{sid}/stream WebSocket connections, validating origin and auth,
sending the Hello handshake, managing heartbeats, and sequencing frames.
"""

from datetime import datetime, timezone
import hashlib
from uuid import UUID, uuid4
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from .connection_manager import manager
from .coordinator import StreamCoordinator
from .schemas import Frame, Hello
from ..modules.auth.repository import Repository as AuthRepo
from ..modules.sessions.repository import Repository as SessionRepo

router = APIRouter()


@router.websocket("/sessions/{sid}/stream")
async def stream(socket: WebSocket, sid: str):
    """Realtime stream endpoint for webcam frames, signals, and heartbeats."""
    settings = socket.app.state.settings

    # 1. Verify Origin header against allowed origins
    origin = socket.headers.get("origin")
    if not origin or origin not in settings.origins:
        await socket.close(code=1008, reason="Origin not allowed")
        return

    # Validate session UUID format
    try:
        session_uuid = UUID(sid)
    except ValueError:
        await socket.close(code=1008, reason="Invalid session ID format")
        return

    # 2. Authenticate user from session cookie or token query parameter
    raw_token = socket.cookies.get(settings.cookie_name)
    if not raw_token:
        raw_token = socket.query_params.get("token")

    if not raw_token:
        await socket.close(code=1008, reason="Authentication required")
        return

    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)

    # Database check for session validity and ownership
    with Session(socket.app.state.engine) as db:
        auth_repo = AuthRepo(db)
        auth_session = auth_repo.get_active_auth_session(token_hash, now)
        if not auth_session:
            await socket.close(code=1008, reason="Invalid or expired session")
            return

        user = auth_repo.get_user_by_id(auth_session.user_id)
        if not user:
            await socket.close(code=1008, reason="User not found")
            return

        session_repo = SessionRepo(db)
        study_session = session_repo.get_session_by_id(str(session_uuid))
        if not study_session or study_session.owner_id != user.id:
            await socket.close(code=1008, reason="Session not found or forbidden")
            return

        current_version = study_session.state_version

    # 3. Accept WebSocket connection
    await socket.accept()

    stream_id = uuid4()
    await manager.register(str(session_uuid), stream_id, socket)
    coordinator = StreamCoordinator(session_id=session_uuid, stream_id=stream_id)

    try:
        # 4. Protocol Hello Handshake
        hello = Hello(
            type="hello",
            protocol_version="0.1.0",
            stream_id=stream_id,
            limits={"max_fps": 30, "max_frame_bytes": 5_000_000},
            server_time=datetime.now(timezone.utc),
        )
        await socket.send_text(hello.model_dump_json())

        # 5. Message receive loop
        while True:
            data = await socket.receive_json()
            msg_type = data.get("type")

            if msg_type == "heartbeat":
                seq = data.get("sequence", 0)
                await socket.send_json({"type": "heartbeat_ack", "sequence": seq})

            elif msg_type == "frame":
                try:
                    frame = Frame.model_validate(data)
                    signal = await coordinator.process_frame(frame, current_version)
                    if signal is not None:
                        await socket.send_text(signal.model_dump_json())
                except Exception:
                    # Ignore malformed frame payloads without dropping stream
                    pass

            elif msg_type in ("visibility_change", "camera_status"):
                # Acknowledge or track client UI state changes
                pass

    except WebSocketDisconnect:
        pass
    finally:
        await manager.unregister(str(session_uuid), stream_id)
