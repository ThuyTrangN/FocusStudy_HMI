"""FocusStudy Realtime WebSocket Endpoint.

Handles /sessions/{sid}/stream WebSocket connections, validating origin and auth,
sending the Hello handshake, managing heartbeats, and sequencing frames.
"""

from datetime import datetime, timezone
import hashlib
import asyncio
import contextlib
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
        if study_session.status in ("completed", "cancelled"):
            await socket.close(code=1008, reason="Session terminated")
            return

        current_version = study_session.state_version

    # 3. Accept WebSocket connection
    await socket.accept()

    stream_id = uuid4()
    await manager.register(str(session_uuid), stream_id, socket)
    coordinator = StreamCoordinator(session_id=session_uuid, stream_id=stream_id,
                                    engine=socket.app.state.engine)
    coordinator._activity_mode = study_session.activity_mode
    visible, camera_on = True, False
    coordinator.set_stream_active(False)
    def camera_event(action):
        from ..modules.sessions import camera_history
        with Session(socket.app.state.engine) as db:
            if action in ("on", "touch"):
                auth = AuthRepo(db).get_active_auth_session(token_hash, datetime.now(timezone.utc))
                if auth is None:
                    camera_history.update(db, session_uuid, stream_id, "auth_expired")
                    db.commit()
                    return
            camera_history.update(db, session_uuid, stream_id, action)
            db.commit()

    pending = None
    send_lock = asyncio.Lock()

    async def send(payload):
        async with send_lock:
            await socket.send_json(payload)

    def valid_context(frame):
        if not manager.is_current(str(session_uuid), stream_id) or not visible or not camera_on:
            return False
        with Session(socket.app.state.engine) as db:
            auth = AuthRepo(db).get_active_auth_session(token_hash, datetime.now(timezone.utc))
            live = SessionRepo(db).get_session_by_id(str(session_uuid))
            return bool(auth and live and live.owner_id == auth.user_id
                        and live.status == "running" and live.state_version == frame.state_version)

    coordinator.valid_context = valid_context

    async def process(frame):
        try:
            signal = await coordinator.process_frame(frame)
            if signal is not None and valid_context(frame):
                await send(signal.model_dump(mode="json"))
                for message in coordinator.drain_messages():
                    if valid_context(frame):
                        await send(message)
        except asyncio.CancelledError:
            raise
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Webcam frame processing failed")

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
            try:
                data = await asyncio.wait_for(socket.receive_json(), timeout=30)
            except asyncio.TimeoutError:
                await socket.close(code=1000, reason="Connection timeout")
                break
            if not manager.is_current(str(session_uuid), stream_id):
                break
            if camera_on:
                camera_event("touch")
            msg_type = data.get("type")

            if msg_type == "heartbeat":
                seq = data.get("sequence", 0)
                await send({"type": "heartbeat_ack", "sequence": seq})

            elif msg_type == "frame":
                try:
                    frame = Frame.model_validate(data)
                    if (frame.frame_id <= coordinator.last_frame_id
                            or frame.captured_at_ms < coordinator.last_captured_at_ms):
                        continue
                    if pending is None or pending.done():
                        pending = asyncio.create_task(process(frame))
                    else:
                        await send({"type": "frame_dropped", "frame_id": frame.frame_id})
                except ValueError:
                    await send({"type": "error", "error": {"message": "Invalid frame"}})

            elif msg_type == "visibility_change":
                visible = not bool(data.get("hidden", False))
                coordinator.set_stream_active(visible and camera_on)
            elif msg_type == "camera_status":
                camera_on = data.get("status") == "on"
                camera_event("on" if camera_on else "camera_off")
                coordinator.set_stream_active(visible and camera_on)

    except WebSocketDisconnect:
        pass
    finally:
        camera_event("disconnected")
        coordinator.set_stream_active(False)
        if pending is not None:
            pending.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await pending
        coordinator._close_observation(int(datetime.now(timezone.utc).timestamp() * 1000))
        await manager.unregister(str(session_uuid), stream_id)
